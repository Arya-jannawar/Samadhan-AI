"""Server-owned historical approvals. Read only approved projections, never raw CSV payloads."""

import json
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Department, HistoricalGrievance, ImportRun
from app.models.review import review_sources
from app.rag.contracts import (
    ApprovedHistoricalDocument,
    ApprovedMetadata,
    Contract,
    Identifier,
    IndexSpec,
    SourceProvenance,
)
from app.rag.storage_paths import read_snapshot, safe_path
from app.services.privacy import load_category_policy

Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
FieldCode = Literal["issue_type", "sanitized_summary", "verified_resolution"]
DatasetKind = Literal["official_historical", "fictional_fixture"]


class ApprovedField(Contract):
    code: FieldCode
    value: Annotated[str, Field(min_length=1, max_length=1400)]

    @field_validator("value")
    @classmethod
    def canonical_value(cls, value: str) -> str:
        if value != value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("Projection must contain single-line, trimmed values")
        return value


def render_fields(fields: tuple[ApprovedField, ...]) -> str:
    """Canonical projection: ordered field labels and original Unicode values."""
    return "\n".join(f"{item.code}: {item.value}" for item in fields)


def content_digest(content: str) -> str:
    return sha256(content.encode("utf-8")).hexdigest()


class DocumentApproval(Contract):
    historical_id: UUID
    metadata: ApprovedMetadata
    provenance: SourceProvenance
    fields: Annotated[tuple[ApprovedField, ...], Field(min_length=1, max_length=3)]
    sanitized_digest: Digest
    status: Literal["approved", "revoked"]

    @model_validator(mode="after")
    def verify_projection(self):
        text = render_fields(self.fields)
        if len(text) > 4096 or content_digest(text) != self.sanitized_digest:
            raise ValueError("Projection digest mismatch")
        if len({item.code for item in self.fields}) != len(self.fields):
            raise ValueError("Duplicate approved field")
        if all(item.code == "verified_resolution" for item in self.fields):
            raise ValueError("An approved issue field is required")
        return self


class ApprovalSnapshot(Contract):
    """Immutable release read from a server-controlled source, never request data."""

    dataset: DatasetKind
    dataset_version: Identifier
    policy_version: Identifier
    # Exact SQL history roster from the authoritative import, including unapproved rows.
    historical_ids: tuple[UUID, ...]
    import_checksum: Digest | None = None
    complete: bool
    intentionally_empty: bool = False
    approvals: tuple[DocumentApproval, ...] = ()

    def manifest_digest(self) -> str:
        """SHA-256 over canonical UTF-8 validated manifest content, preserving array order."""
        return content_digest(
            json.dumps(
                self.model_dump(mode="json"),
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )

    @model_validator(mode="after")
    def coherent(self):
        roster = set(self.historical_ids)
        if len(roster) != len(self.historical_ids):
            raise ValueError("Duplicate historical ID")
        if self.intentionally_empty != (self.complete and not roster):
            raise ValueError("Empty snapshots require explicit intent")
        if (self.import_checksum is not None) != (self.dataset == "official_historical"):
            raise ValueError("Official snapshots require import provenance")
        seen = set()
        for entry in self.approvals:
            if entry.historical_id not in roster or entry.historical_id in seen:
                raise ValueError("Approval does not identify a unique roster member")
            seen.add(entry.historical_id)
            if (
                entry.provenance.dataset != self.dataset
                or entry.provenance.dataset_version != self.dataset_version
                or entry.provenance.policy_version != self.policy_version
            ):
                raise ValueError("Approval belongs to another release")
        return self


class ApprovalAuthority:
    """Read a locally managed release on every access so revocations take effect."""

    def __init__(self, path: Path):
        self._path = safe_path(path, regular_file=True)

    def current(self) -> ApprovalSnapshot:
        data = read_snapshot(self._path, 16 * 1024 * 1024)
        return ApprovalSnapshot.model_validate_json(data)


def validate_snapshot(session: Session, snapshot: ApprovalSnapshot, spec: IndexSpec) -> None:
    """Require complete authoritative membership before any generation can publish."""
    if not snapshot.complete or (
        snapshot.dataset,
        snapshot.dataset_version,
        snapshot.policy_version,
    ) != (spec.dataset, spec.dataset_version, spec.policy_version):
        raise ValueError("Incompatible or incomplete snapshot")
    actual_ids = set(session.scalars(select(HistoricalGrievance.id)))
    if actual_ids != {str(key) for key in snapshot.historical_ids}:
        raise ValueError("Snapshot does not match SQL historical membership")
    if snapshot.dataset == "official_historical":
        run = session.scalar(
            select(ImportRun).where(
                ImportRun.dataset_name == "mock_grievance_history",
                ImportRun.checksum == snapshot.import_checksum,
                ImportRun.status == "completed",
                ImportRun.record_count == len(actual_ids),
            )
        )
        if run is None:
            raise ValueError("Historical import is not verified")
    elif session.scalar(select(ImportRun.id).limit(1)) is not None:
        witnessed = set(
            session.scalars(
                select(review_sources.c.historical_id).where(
                    review_sources.c.dataset == "fictional_fixture"
                )
            )
        )
        history_run = session.scalar(
            select(ImportRun).where(ImportRun.dataset_name == "mock_grievance_history")
        )
        if (
            not actual_ids
            or witnessed != actual_ids
            or history_run is None
            or (history_run.checksum, history_run.status, history_run.record_count)
            != (spec.dataset_version, "completed", len(actual_ids))
        ):
            raise ValueError(
                "Fictional snapshots require an isolated database without imports or a bound fictional batch"
            )


def approved_document(
    session: Session, entry: DocumentApproval
) -> ApprovedHistoricalDocument | None:
    """Resolve the current SQL relationship and policy for a trusted approval."""
    if entry.status != "approved":
        return None
    row = session.execute(
        select(HistoricalGrievance.category_id, HistoricalGrievance.department_id)
        .join(Department, Department.id == HistoricalGrievance.department_id)
        .where(HistoricalGrievance.id == str(entry.historical_id))
    ).one_or_none()
    if row is None or tuple(row) != (
        str(entry.metadata.category_id),
        str(entry.metadata.department_id),
    ):
        return None
    policy, _ = load_category_policy(session, str(entry.metadata.category_id))
    if not policy.external_processing_allowed or policy.human_review_required:
        return None
    text = render_fields(entry.fields)
    if content_digest(text) != entry.sanitized_digest:
        return None
    return ApprovedHistoricalDocument(
        historical_id=entry.historical_id,
        metadata=entry.metadata,
        provenance=entry.provenance,
        approved_text=text,
    )


def reviewed_index_document(db, entry):
    """An imported batch or official domain requires witnessed approval before embedding."""
    from app.models import HistoricalApprovalRevision
    from app.rag.reviewer import witnessed

    projected = approved_document(db, entry)
    if projected is None:
        return None
    if entry.provenance.dataset == "official_historical" or db.scalar(
        select(review_sources.c.historical_id).limit(1)
    ):
        doc = db.get(HistoricalApprovalRevision, str(entry.provenance.document_revision))
        hist = db.get(HistoricalGrievance, str(entry.historical_id))
        if (
            doc is None
            or hist is None
            or doc.historical_id != hist.id
            or doc.active_slot != 1
            or doc.status != "approved"
            or doc.digest != entry.sanitized_digest
            or (doc.dataset_version, doc.policy_version)
            != (entry.provenance.dataset_version, entry.provenance.policy_version)
            or not witnessed(db, entry.provenance.dataset, hist, doc)
        ):
            return None
    return projected
