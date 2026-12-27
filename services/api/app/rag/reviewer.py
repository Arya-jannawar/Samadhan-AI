"""Authenticated internal review operations. Configure the domain, manifest and primary on the server."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID, uuid4

import jwt
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import DomainError
from app.core.tokens import decode_access_token
from app.models import HistoricalApprovalRevision, HistoricalGrievance, ResolutionAttestation
from app.models.review import review_decisions, review_mandates
from app.rag.contracts import Contract, IndexSpec
from app.rag.preprocessing import ApprovalAuthority, Digest, validate_snapshot
from app.rag.release_authority import (
    _approve_locked,
    _attest_locked,
    _revoke_locked,
    lock_expected_domain,
)
from app.services.authorization import authorize
from app.services.release_locks import actor_version, advance_domains, lock_domains
from app.services.review_source import source_checksum

Operation = Literal["approve", "attest", "revoke", "withdraw"]
REASONS = {
    "approve": "sanitized_projection_reviewed",
    "attest": "resolution_corroborated",
    "revoke": "approval_withdrawn",
    "withdraw": "corroboration_withdrawn",
}


class ReviewIntent(Contract):
    operation: Operation
    historical_id: UUID
    document_revision: UUID
    digest: Digest
    source_checksum: Digest
    expected_epoch: int
    attestation_id: UUID | None = None
    corroboration_digest: Digest | None = None


def set_mandate(db, actor_id, department_id, dataset, operation, *, granted):
    """Restricted provisioning operation. Never exposed through public registration or an API."""
    if operation not in REASONS or type(granted) is not bool:
        raise ValueError("Invalid reviewer mandate")
    domains = lock_domains(db, (dataset,))
    version = actor_version(db, actor_id)
    key = dict(actor_id=actor_id, department_id=department_id, dataset=dataset, operation=operation)
    query = select(review_mandates.c.actor_id).filter_by(**key)
    exists = db.scalar(query) is not None
    if granted != exists:
        db.execute(
            review_mandates.insert().values(**key)
            if granted
            else delete(review_mandates).filter_by(**key)
        )
        version.version += 1
        advance_domains(db, domains)


def decision_for(db, operation, document, attestation=None):
    q = select(review_decisions).where(
        review_decisions.c.operation == operation,
        review_decisions.c.document_revision == document.id,
        review_decisions.c.historical_id == document.historical_id,
        review_decisions.c.domain_id == document.domain_id,
        review_decisions.c.digest == document.digest,
        review_decisions.c.dataset_version == document.dataset_version,
        review_decisions.c.policy_version == document.policy_version,
        review_decisions.c.attestation_id == attestation,
    )
    return db.execute(q).mappings().one_or_none()


def witnessed(db, dataset, history, document, attestation=None):
    approval = decision_for(db, "approve", document)
    checksum = source_checksum(db, history, dataset)

    def bound(row):
        return row is not None and (row.import_checksum, row.department_id, row.category_id) == (
            checksum,
            history.department_id,
            history.category_id,
        )

    if not bound(approval):
        return False
    if attestation is None:
        return True
    att = decision_for(db, "attest", document, attestation)
    return bound(att) and att.actor_id != approval.actor_id


@dataclass(frozen=True)
class ReviewService:
    sessions: sessionmaker[Session]
    auth: Settings
    spec: IndexSpec
    authority: ApprovalAuthority

    def decide(self, token: str, intent: ReviewIntent, correlation: UUID) -> UUID:
        if not self.auth.auth_enabled or not token:
            raise DomainError("unauthorized", "Authentication required", 401)
        try:
            actor = decode_access_token(token, self.auth)["sub"]
        except jwt.InvalidTokenError:
            raise DomainError("unauthorized", "Authentication required", 401) from None
        if type(correlation) is not UUID:
            raise ValueError("Invalid server correlation")
        intent = ReviewIntent.model_validate(intent.model_dump())
        if (intent.operation == "attest") != (intent.corroboration_digest is not None):
            raise ValueError("Independent corroboration reference required")
        if (intent.operation == "withdraw") != (intent.attestation_id is not None):
            raise ValueError("Unexpected attestation target")
        with self.sessions.begin() as db:
            domain = lock_expected_domain(db, self.spec.dataset, intent.expected_epoch)
            history = db.get(HistoricalGrievance, str(intent.historical_id))
            denied = DomainError("review_denied", "Review unavailable", 403)
            try:
                actor_version(db, actor, shared=True)
            except ValueError:
                raise denied from None
            if (
                history is None
                or not authorize(
                    db, actor, "grievance.read_department", department_id=history.department_id
                ).allowed
            ):
                raise denied
            mandate = db.scalar(
                select(review_mandates.c.actor_id).filter_by(
                    actor_id=actor,
                    dataset=domain.dataset,
                    department_id=history.department_id,
                    operation=intent.operation,
                )
            )
            if not mandate:
                raise denied
            checksum = source_checksum(db, history, domain.dataset)
            if checksum != intent.source_checksum:
                raise ValueError("Source provenance mismatch")
            doc_id = str(intent.document_revision)
            doc = db.get(HistoricalApprovalRevision, doc_id)
            att_id = str(intent.attestation_id) if intent.attestation_id else None
            if intent.operation != "approve" and (
                doc is None
                or (doc.historical_id, doc.domain_id, doc.digest, doc.status)
                != (history.id, domain.id, intent.digest, "approved")
                or doc.active_slot != 1
            ):
                raise ValueError("Active revision mismatch")
            if intent.operation in ("approve", "attest"):
                if any(
                    history.source_payload.get(f) != "False"
                    for f in ("sensitive", "identity_hiding")
                ):
                    raise denied
                snap = self.authority.current()
                validate_snapshot(db, snap, self.spec)
                if (
                    snap.import_checksum
                    if domain.dataset == "official_historical"
                    else snap.dataset_version
                ) != checksum:
                    raise ValueError("Manifest source mismatch")
                entry = next(
                    (
                        e
                        for e in snap.approvals
                        if (e.historical_id, e.provenance.document_revision, e.sanitized_digest)
                        == (intent.historical_id, intent.document_revision, intent.digest)
                    ),
                    None,
                )
                if entry is None:
                    raise ValueError("Reviewed fields unavailable")
                if intent.operation == "approve":
                    _approve_locked(db, domain, entry)
                    doc = db.get(HistoricalApprovalRevision, doc_id)
                else:
                    prior = decision_for(db, "approve", doc)
                    if not witnessed(db, domain.dataset, history, doc) or prior.actor_id == actor:
                        raise denied
                    att_id = _attest_locked(db, domain, entry)
            elif intent.operation == "withdraw":
                att = db.get(ResolutionAttestation, att_id)
                if att is None or att.document_revision != doc_id:
                    raise ValueError("Attestation revision mismatch")
                _revoke_locked(db, domain, ResolutionAttestation, intent.attestation_id)
            else:
                _revoke_locked(db, domain, HistoricalApprovalRevision, intent.document_revision)
            db.execute(
                review_decisions.insert().values(
                    id=str(uuid4()),
                    actor_id=actor,
                    operation=intent.operation,
                    domain_id=domain.id,
                    historical_id=history.id,
                    department_id=history.department_id,
                    category_id=history.category_id,
                    document_revision=doc.id,
                    attestation_id=att_id,
                    digest=doc.digest,
                    import_checksum=checksum,
                    dataset_version=doc.dataset_version,
                    policy_version=doc.policy_version,
                    reason=REASONS[intent.operation],
                    corroboration_digest=intent.corroboration_digest,
                    correlation_id=str(correlation),
                )
            )
        return UUID(att_id or doc_id)
