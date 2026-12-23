"""Authoritative SQL checks for staff historical retrieval."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import GrievanceDraft, HistoricalGrievance
from app.rag.contracts import ApprovedMetadata, RetrievedEvidence, SourceProvenance, VectorHit
from app.services.authorization import authorize
from app.services.grievance_resource import load_authorizable_grievance
from app.services.privacy import load_category_policy

# Track A consumes the shared provenance value. Manifest layout is an integration decision.
ApprovalLookup = Callable[[Session, UUID], SourceProvenance | None]


@dataclass(frozen=True)
class StaffScope:
    owner_id: UUID
    draft_id: UUID
    category_id: UUID
    department_id: UUID
    version: int


def _uuid(value: str) -> UUID:
    identifier = UUID(value)
    if str(identifier) != value:
        raise ValueError("Expected canonical SQL identifier")
    return identifier


def staff_scope(session: Session, actor_id: str, grievance_id: UUID) -> StaffScope:
    denied = DomainError("resource_unavailable", "Resource unavailable", 404)
    grievance = load_authorizable_grievance(session, str(grievance_id))
    if grievance is None:
        raise denied
    draft = session.get(GrievanceDraft, grievance.source_draft_id)
    if draft is None or draft.confirmed_by_id != grievance.owner_id or draft.confirmed_at is None:
        raise denied
    try:
        scope = StaffScope(
            owner_id=_uuid(grievance.owner_id),
            draft_id=_uuid(grievance.source_draft_id),
            category_id=_uuid(grievance.category_id),
            department_id=_uuid(grievance.department_id),
            version=grievance.version,
        )
    except (TypeError, ValueError, AttributeError):
        raise denied from None
    if not authorize(
        session, actor_id, "grievance.read_department", department_id=str(scope.department_id)
    ).allowed:
        raise denied
    policy, _ = load_category_policy(session, str(scope.category_id))
    # Check raw SQL values before SQLite's ORM Boolean conversion.
    flags = session.execute(
        text(
            "SELECT sensitive_snapshot, identity_hiding_snapshot, human_review_required "
            "FROM grievances WHERE id = :id"
        ),
        {"id": str(grievance_id)},
    ).first()
    if (
        flags is None
        or any(not (value is False or (type(value) is int and value == 0)) for value in flags)
        or not policy.external_processing_allowed
        or policy.human_review_required
    ):
        raise denied
    return scope


def verify_hits(
    session: Session,
    scope: StaffScope,
    hits: tuple[VectorHit, ...],
    index_version: str,
    approval: ApprovalLookup,
) -> tuple[RetrievedEvidence, ...]:
    # Select only IDs and relationship columns. Never load historical source_payload.
    rows = session.execute(
        select(
            HistoricalGrievance.id,
            HistoricalGrievance.category_id,
            HistoricalGrievance.department_id,
        ).where(HistoricalGrievance.id.in_([str(hit.historical_id) for hit in hits]))
    )
    scopes = {row.id: (row.category_id, row.department_id) for row in rows}
    policy, _ = load_category_policy(session, str(scope.category_id))
    if not policy.external_processing_allowed or policy.human_review_required:
        return ()
    verified = []
    for hit in hits:
        if scopes.get(str(hit.historical_id)) != (str(scope.category_id), str(scope.department_id)):
            continue
        current = approval(session, hit.historical_id)
        if not isinstance(current, SourceProvenance):
            continue
        if SourceProvenance.model_validate(current.model_dump()) != hit.provenance:
            continue
        verified.append(
            RetrievedEvidence(
                historical_id=hit.historical_id,
                metadata=ApprovedMetadata(
                    category_id=scope.category_id, department_id=scope.department_id
                ),
                provenance=hit.provenance,
                index_version=index_version,
            )
        )
    return tuple(verified)
