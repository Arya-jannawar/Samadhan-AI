"""Atomic imports with legacy minimum fields or explicit HackFusion semantic validation.

An identical batch is a no-op. Changed checksums and pre-existing identifiers are
rejected for manual review; existing records are never updated or deleted.
"""

import csv
import hashlib
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Integer, select, type_coerce
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import Category, Department, HistoricalGrievance, ImportRun
from app.models.core import CategoryPolicyWrite
from app.models.review import review_sources
from app.services.dataset_semantics import (
    EXPECTED_COUNTS,
    HEADERS,
    ValidationReport,
    csv_stream,
    validate_sources,
)
from app.services.release_locks import advance_domains, lock_domains
from app.services.review_source import (
    APPROVED_HASHES,
    payload_digest,
    source_checksum,
    validate_domain_bytes,
)

DATASET_CONTRACT = {
    "department_directory": ("department_id", "department_name"),
    "grievance_category_master": (
        "category_id",
        "category",
        "responsible_department_id",
        "sensitive",
        "identity_hiding",
    ),
    "mock_grievance_history": ("grievance_id", "category_id", "department_id"),
}
ID_FIELDS = {name: fields[0] for name, fields in HEADERS.items()}


@dataclass(frozen=True)
class ImportResult:
    dataset_name: str
    imported: bool
    record_count: int


def _bool(value: str, field: str) -> bool:
    value = value.strip().lower()
    if value in {"true", "1", "yes"}:
        return True
    if value in {"false", "0", "no"}:
        return False
    raise DomainError("dataset_value_invalid", f"{field} must be boolean", 422)


def _rows(raw: bytes, name: str) -> tuple[list[dict[str, str]], str]:
    try:
        reader = csv.DictReader(csv_stream(raw), strict=True)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)) or not set(DATASET_CONTRACT[name]).issubset(headers):
            raise DomainError(
                "dataset_headers_invalid", f"{name} has missing or duplicate headers", 422
            )
        rows = list(reader)
    except (UnicodeError, csv.Error) as exc:
        raise DomainError(
            "dataset_value_invalid", f"{name} has invalid encoding or CSV syntax", 422
        ) from exc
    if any(
        None in row
        or any(value is None for value in row.values())
        or any(not row[field].strip() for field in DATASET_CONTRACT[name])
        for row in rows
    ):
        raise DomainError(
            "dataset_value_invalid", f"{name} has malformed rows or empty required values", 422
        )
    ids = [row[ID_FIELDS[name]] for row in rows]
    if any(value != value.strip() or len(value) > 128 for value in ids) or len(ids) != len(
        set(ids)
    ):
        raise DomainError("dataset_ids_invalid", f"{name} has invalid or duplicate IDs", 422)
    if len(rows) != EXPECTED_COUNTS[name]:
        raise DomainError(
            "dataset_count_invalid",
            f"{name} expected {EXPECTED_COUNTS[name]} rows, found {len(rows)}",
            422,
        )
    name_field = {
        "department_directory": "department_name",
        "grievance_category_master": "category",
    }.get(name)
    if name_field and any(len(row[name_field]) > 255 for row in rows):
        raise DomainError("dataset_value_invalid", f"{name} contains an overlong name", 422)
    return rows, hashlib.sha256(raw).hexdigest()


class OfficialDatasetImporter:
    """Own one atomic transaction; callers must provide a transaction-free session."""

    def __init__(self, session: Session, paths: dict[str, Path]) -> None:
        self.session, self.paths = session, paths

    def _require_fresh_session(self) -> None:
        if self.session.in_transaction():
            raise DomainError(
                "dataset_transaction_active",
                "Importer requires a transaction-free session; finish caller work first",
                409,
            )

    def _read_sources(self) -> dict[str, bytes]:
        sources = {}
        for name in DATASET_CONTRACT:
            path = self.paths.get(name)
            if path is None or not path.is_file():
                raise DomainError("dataset_missing", f"Required dataset is missing: {name}", 422)
            sources[name] = path.read_bytes()
        return sources

    def import_hackfusion(
        self, *, review_dataset: str | None = None
    ) -> tuple[ValidationReport, list[ImportResult]]:
        """Fixed-batch v1. Blocking findings return zero results before any transaction."""
        self._require_fresh_session()
        if self.paths.keys() - DATASET_CONTRACT.keys():
            raise DomainError("unexpected_dataset", "Unexpected dataset in strict batch", 422)
        sources = self._read_sources()
        report = validate_sources(sources, fixed_batch=True)
        if report.outcome == "blocked":
            return report, []
        if review_dataset is not None:
            validate_domain_bytes(review_dataset, sources)
        return report, self._import_sources(sources, review_dataset)

    def import_all(self) -> list[ImportResult]:
        """Compatibility entry point for the original minimum-header contract."""
        self._require_fresh_session()
        sources = self._read_sources()
        if any(
            hashlib.sha256(raw).hexdigest() in APPROVED_HASHES.values() for raw in sources.values()
        ):
            raise DomainError(
                "strict_contract_required", "Select the strict HackFusion importer", 422
            )
        return self._import_sources(sources)

    def _import_sources(
        self, sources: dict[str, bytes], review_dataset: str | None = None
    ) -> list[ImportResult]:
        data = {name: _rows(raw, name) for name, raw in sources.items()}
        departments = {row["department_id"] for row in data["department_directory"][0]}
        categories = {row["category_id"] for row in data["grievance_category_master"][0]}
        for row in data["grievance_category_master"][0]:
            _bool(row["sensitive"], "sensitive")
            _bool(row["identity_hiding"], "identity_hiding")
            if row["responsible_department_id"] not in departments:
                raise DomainError(
                    "dataset_foreign_key_invalid", "category references unknown department", 422
                )
        for row in data["mock_grievance_history"][0]:
            if row["category_id"] not in categories or row["department_id"] not in departments:
                raise DomainError(
                    "dataset_foreign_key_invalid",
                    "history references unknown category or department",
                    422,
                )
        with self.session.begin():
            domains = lock_domains(self.session)
            existing = list(
                self.session.scalars(select(ImportRun).execution_options(populate_existing=True))
            )
            if existing:
                checksums = {(run.dataset_name, run.checksum) for run in existing}
                if len(existing) != len(data) or checksums != {
                    (name, checksum) for name, (_, checksum) in data.items()
                }:
                    raise DomainError(
                        "dataset_changed", "existing imports differ; manual review required", 409
                    )
                if any(
                    run.status != "completed" or run.record_count != len(data[run.dataset_name][0])
                    for run in existing
                ):
                    raise DomainError(
                        "dataset_integrity_mismatch",
                        "import metadata mismatch; manual review required",
                        409,
                    )
                self._verify_existing(data)
                if review_dataset is not None:
                    for history in self.session.scalars(select(HistoricalGrievance)):
                        if (
                            source_checksum(self.session, history, review_dataset)
                            != data["mock_grievance_history"][1]
                        ):
                            raise ValueError("Historical source mismatch")
                return [ImportResult(name, False, len(rows)) for name, (rows, _) in data.items()]
            for name, model in (
                ("department_directory", Department),
                ("grievance_category_master", Category),
                ("mock_grievance_history", HistoricalGrievance),
            ):
                ids = [row[ID_FIELDS[name]] for row in data[name][0]]
                if self.session.scalar(select(model.id).where(model.external_id.in_(ids)).limit(1)):
                    raise DomainError(
                        "dataset_ids_conflict", f"{name} conflicts with existing records", 409
                    )
            dept_map = {}
            for row in data["department_directory"][0]:
                model = Department(
                    external_id=row["department_id"],
                    name=row["department_name"],
                    source_payload=row,
                )
                self.session.add(model)
                dept_map[row["department_id"]] = model
            cat_map = {}
            for row in data["grievance_category_master"][0]:
                model = Category(
                    external_id=row["category_id"],
                    name=row["category"],
                    department=dept_map[row["responsible_department_id"]],
                    is_sensitive=_bool(row["sensitive"], "sensitive"),
                    is_identity_hiding=_bool(row["identity_hiding"], "identity_hiding"),
                    source_payload=row,
                )
                self.session.add(model)
                cat_map[row["category_id"]] = model
            imported_history = []
            for row in data["mock_grievance_history"][0]:
                imported_history.append(
                    HistoricalGrievance(
                        external_id=row["grievance_id"],
                        category=cat_map[row["category_id"]],
                        department=dept_map[row["department_id"]],
                        source_payload=row,
                    )
                )
            self.session.add_all(imported_history)
            for name, (rows, checksum) in data.items():
                self.session.add(
                    ImportRun(
                        dataset_name=name,
                        checksum=checksum,
                        record_count=len(rows),
                        status="completed",
                        detail="source values preserved",
                    )
                )
            self.session.flush()
            if review_dataset is not None:
                run_id = self.session.scalar(
                    select(ImportRun.id).where(ImportRun.dataset_name == "mock_grievance_history")
                )
                self.session.execute(
                    review_sources.insert(),
                    [
                        dict(
                            historical_id=h.id,
                            dataset=review_dataset,
                            import_id=run_id,
                            category_id=h.category_id,
                            department_id=h.department_id,
                            payload_digest=payload_digest(h.source_payload),
                        )
                        for h in imported_history
                    ],
                )
            advance_domains(self.session, domains)
        return [ImportResult(name, True, len(rows)) for name, (rows, _) in data.items()]

    def _verify_existing(self, data: dict) -> None:
        """Compare imported identifiers, payloads and mapped fields without changing records."""
        models = {
            "department_directory": Department,
            "grievance_category_master": Category,
            "mock_grievance_history": HistoricalGrievance,
        }
        stored = {}
        for name, model in models.items():
            rows = data[name][0]
            ids = [row[ID_FIELDS[name]] for row in rows]
            records = self.session.scalars(
                select(model)
                .where(model.external_id.in_(ids))
                .execution_options(populate_existing=True)
            ).all()
            stored[name] = {record.external_id: record for record in records}
            if len(records) != len(rows) or any(
                stored[name][row[ID_FIELDS[name]]].source_payload != row
                for row in rows
                if row[ID_FIELDS[name]] in stored[name]
            ):
                raise DomainError(
                    "dataset_integrity_mismatch",
                    "imported records differ; manual review required",
                    409,
                )
        departments = stored["department_directory"]
        categories = stored["grievance_category_master"]
        # Read raw operational values: SQLite can contain non-boolean integers
        # that SQLAlchemy's Boolean result processor would otherwise coerce to True.
        policy_rows = self.session.execute(
            select(
                Category.external_id,
                type_coerce(Category.is_sensitive, Integer),
                type_coerce(Category.is_identity_hiding, Integer),
                CategoryPolicyWrite.sensitive,
                CategoryPolicyWrite.identity_hiding,
            )
            .outerjoin(CategoryPolicyWrite, CategoryPolicyWrite.category_id == Category.id)
            .where(Category.external_id.in_(categories))
        )
        policies = {
            key: (sensitive, hidden, written_sensitive, written_hidden)
            for key, sensitive, hidden, written_sensitive, written_hidden in policy_rows
        }
        for row in data["department_directory"][0]:
            if departments[row["department_id"]].name != row["department_name"]:
                raise DomainError(
                    "dataset_integrity_mismatch",
                    "imported department differs; manual review required",
                    409,
                )
        for row in data["grievance_category_master"][0]:
            record = categories[row["category_id"]]
            sensitive, hidden, written_sensitive, written_hidden = policies[row["category_id"]]
            # The original flags have already been checked by exact source_payload equality.
            expected_policy = (
                (
                    _bool(row["sensitive"], "sensitive"),
                    _bool(row["identity_hiding"], "identity_hiding"),
                )
                if written_sensitive is None
                else (written_sensitive, written_hidden)
            )
            if (
                record.name != row["category"]
                or record.responsible_department_id
                != departments[row["responsible_department_id"]].id
                or (sensitive, hidden) != expected_policy
            ):
                raise DomainError(
                    "dataset_integrity_mismatch",
                    "imported category differs; manual review required",
                    409,
                )
        for row in data["mock_grievance_history"][0]:
            record = stored["mock_grievance_history"][row["grievance_id"]]
            if (
                record.category_id != categories[row["category_id"]].id
                or record.department_id != departments[row["department_id"]].id
            ):
                raise DomainError(
                    "dataset_integrity_mismatch",
                    "imported history differs; manual review required",
                    409,
                )
