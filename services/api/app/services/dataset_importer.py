import csv
import hashlib
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import Category, Department, HistoricalGrievance, ImportRun

# Provisional contract exercised solely with fictional fixtures. Replace only after guide review.
DATASET_CONTRACT = {
    "department_directory": ("department_id", "department_name"),
    "grievance_category_master": ("category_id", "category_name", "responsible_department_id", "is_sensitive", "is_identity_hiding"),
    "mock_grievance_history": ("grievance_id", "category_id", "department_id"),
}
EXPECTED_COUNTS = {"department_directory": 20, "grievance_category_master": 30, "mock_grievance_history": 800}


@dataclass(frozen=True)
class ImportResult:
    dataset_name: str
    imported: bool
    record_count: int


def _rows(path: Path, name: str) -> tuple[list[dict[str, str]], str]:
    if not path.is_file():
        raise DomainError("dataset_missing", f"Required dataset is missing: {path}", 422)
    raw = path.read_bytes()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = set(DATASET_CONTRACT[name]) - set(reader.fieldnames or [])
        if missing:
            raise DomainError("dataset_headers_invalid", f"{name} missing headers: {', '.join(sorted(missing))}", 422)
        rows = list(reader)
    if len(rows) != EXPECTED_COUNTS[name]:
        raise DomainError("dataset_count_invalid", f"{name} expected {EXPECTED_COUNTS[name]} rows, found {len(rows)}", 422)
    return rows, hashlib.sha256(raw).hexdigest()


def _bool(value: str, field: str) -> bool:
    if value.lower() in {"true", "1", "yes"}: return True
    if value.lower() in {"false", "0", "no"}: return False
    raise DomainError("dataset_value_invalid", f"{field} must be boolean", 422)


class OfficialDatasetImporter:
    """Validates all files before transactional writes; does not write live grievances."""
    def __init__(self, session: Session, paths: dict[str, Path]) -> None:
        self.session, self.paths = session, paths

    def import_all(self) -> list[ImportResult]:
        data = {name: _rows(self.paths[name], name) for name in DATASET_CONTRACT}
        with self.session.begin():
            result = [self._departments(*data["department_directory"])]
            self.session.flush()
            result.append(self._categories(*data["grievance_category_master"]))
            self.session.flush()
            result.append(self._history(*data["mock_grievance_history"]))
        return result

    def _already(self, name: str, checksum: str) -> bool:
        return self.session.scalar(select(ImportRun.id).where(ImportRun.dataset_name == name, ImportRun.checksum == checksum)) is not None
    def _run(self, name: str, checksum: str, rows: list[dict[str, str]]) -> None:
        self.session.add(ImportRun(dataset_name=name, checksum=checksum, record_count=len(rows), status="completed", detail="source values preserved"))

    def _departments(self, rows: list[dict[str, str]], checksum: str) -> ImportResult:
        name = "department_directory"
        if self._already(name, checksum): return ImportResult(name, False, len(rows))
        ids = [r["department_id"].strip() for r in rows]
        if not all(ids) or len(ids) != len(set(ids)): raise DomainError("dataset_ids_invalid", "department IDs must be unique", 422)
        self.session.add_all([Department(external_id=r["department_id"].strip(), name=r["department_name"].strip(), source_payload=r) for r in rows]); self._run(name, checksum, rows)
        return ImportResult(name, True, len(rows))

    def _categories(self, rows: list[dict[str, str]], checksum: str) -> ImportResult:
        name = "grievance_category_master"
        if self._already(name, checksum): return ImportResult(name, False, len(rows))
        for r in rows:
            dept = self.session.scalar(select(Department).where(Department.external_id == r["responsible_department_id"].strip()))
            if not dept: raise DomainError("dataset_foreign_key_invalid", "category references unknown department", 422)
            self.session.add(Category(external_id=r["category_id"].strip(), name=r["category_name"].strip(), department=dept, is_sensitive=_bool(r["is_sensitive"], "is_sensitive"), is_identity_hiding=_bool(r["is_identity_hiding"], "is_identity_hiding"), source_payload=r))
        self._run(name, checksum, rows); return ImportResult(name, True, len(rows))

    def _history(self, rows: list[dict[str, str]], checksum: str) -> ImportResult:
        name = "mock_grievance_history"
        if self._already(name, checksum): return ImportResult(name, False, len(rows))
        for r in rows:
            cat = self.session.scalar(select(Category).where(Category.external_id == r["category_id"].strip()))
            dept = self.session.scalar(select(Department).where(Department.external_id == r["department_id"].strip()))
            if not cat or not dept or cat.responsible_department_id != dept.id: raise DomainError("dataset_foreign_key_invalid", "history references invalid category/department", 422)
            self.session.add(HistoricalGrievance(external_id=r["grievance_id"].strip(), category=cat, department=dept, source_payload=r))
        self._run(name, checksum, rows); return ImportResult(name, True, len(rows))
