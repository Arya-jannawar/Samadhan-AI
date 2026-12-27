"""Internal receipt preparation. These checks do not authorize release or acquire locks."""

from typing import Annotated
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Grievance, HistoricalGrievance, User
from app.models.rag_release import (
    ActorAuthorizationVersion,
    GenerationIntegrity,
    HistoricalApprovalRevision,
    QueryProjectionRevision,
    ReceiptEvidence,
    ReleaseDomain,
    ReleaseGeneration,
    ReleaseReceipt,
    ResolutionAttestation,
)
from app.rag.contracts import MAX_TOP_K, Contract
from app.rag.preprocessing import Digest
from app.rag.vector_store import Generation, GenerationSearch
from app.services.audit import AuditInput, append_audit

Positive = Annotated[int, Field(gt=0)]


class SelectedEvidence(Contract):
    historical_id: UUID
    document_revision: UUID
    sanitized_digest: Digest
    attestation_revision: UUID


class ReleaseCandidate(Contract):
    decision_id: UUID
    actor_id: UUID
    grievance_id: UUID
    grievance_version: Positive
    actor_version: Positive
    domain_id: UUID
    domain_epoch: Positive
    projection_revision: UUID
    projection_digest: Digest
    generation_id: UUID
    evidence: Annotated[tuple[SelectedEvidence, ...], Field(min_length=1, max_length=MAX_TOP_K)]

    @model_validator(mode="after")
    def distinct_revisions(self):
        for field in ("historical_id", "document_revision", "attestation_revision"):
            if len({getattr(item, field) for item in self.evidence}) != len(self.evidence):
                raise ValueError("Duplicate evidence identity")
        return self


class ReceiptMismatch(ValueError):
    """Safe internal classification; callers must suppress the response."""


def generation_matches(
    bound: ReleaseGeneration | None, generation: Generation, domain_id: str
) -> bool:
    spec = generation.spec
    return bound is not None and (
        bound.id,
        bound.active_slot,
        bound.domain_id,
        bound.index_version,
        bound.contract_version,
        bound.dimensions,
        bound.row_count,
        bound.dataset_version,
        bound.policy_version,
        bound.model_id,
        bound.model_revision,
    ) == (
        str(generation.id),
        1,
        domain_id,
        spec.index_version,
        spec.contract_version,
        spec.model.dimensions,
        generation.count,
        spec.dataset_version,
        spec.policy_version,
        spec.model.model_id,
        spec.model.model_revision,
    )


def integrity_matches(seal: GenerationIntegrity | None, generation: Generation) -> bool:
    return (
        seal is not None
        and seal.generation_id == str(generation.id)
        and (seal.artifact_format, seal.artifact_sha256, seal.manifest_sha256)
        == ("sqlite-f32le-v1", generation.artifact_sha256, generation.manifest_sha256)
    )


def validate_candidate(
    db: Session, candidate: ReleaseCandidate, searched: GenerationSearch
) -> None:
    c = ReleaseCandidate.model_validate(candidate.model_dump(warnings=False))
    searched = GenerationSearch.model_validate(searched.model_dump(warnings=False))
    generation = searched.generation
    domain = db.get(ReleaseDomain, str(c.domain_id), populate_existing=True)
    if domain is None:
        raise ReceiptMismatch("authority_unavailable")
    if domain.status != "enabled":
        raise ReceiptMismatch("domain_not_ready")
    if domain.epoch != c.domain_epoch:
        raise ReceiptMismatch("stale_candidate")
    actor = db.get(ActorAuthorizationVersion, str(c.actor_id), populate_existing=True)
    if actor is None:
        raise ReceiptMismatch("authority_unavailable")
    grievance = db.execute(
        select(Grievance.version, Grievance.department_id, Grievance.category_id).where(
            Grievance.id == str(c.grievance_id)
        )
    ).one_or_none()
    if (
        actor.version != c.actor_version
        or grievance is None
        or grievance.version != c.grievance_version
        or db.scalar(select(User.is_active).where(User.id == actor.actor_id)) is not True
    ):
        raise ReceiptMismatch("stale_candidate")
    spec = generation.spec
    bound = db.get(ReleaseGeneration, str(c.generation_id), populate_existing=True)
    if (
        generation.id != c.generation_id
        or domain.dataset != spec.dataset
        or not generation_matches(bound, generation, domain.id)
        or not integrity_matches(
            db.get(GenerationIntegrity, str(c.generation_id), populate_existing=True), generation
        )
    ):
        raise ReceiptMismatch("generation_incompatible")
    projection = db.get(QueryProjectionRevision, str(c.projection_revision), populate_existing=True)
    if projection is None or projection.status != "approved" or projection.active_slot != 1:
        raise ReceiptMismatch("projection_unapproved")
    if (
        projection.domain_id,
        projection.grievance_id,
        projection.grievance_version,
        projection.digest,
        projection.policy_version,
    ) != (
        domain.id,
        str(c.grievance_id),
        c.grievance_version,
        c.projection_digest,
        spec.policy_version,
    ):
        raise ReceiptMismatch("stale_candidate")
    from app.models.review import review_sources
    from app.rag.reviewer import witnessed

    require_review = (
        domain.dataset == "official_historical"
        or db.scalar(select(review_sources.c.historical_id).limit(1)) is not None
    )
    selected = {item.historical_id for item in c.evidence}
    hits = [hit for hit in searched.hits if hit.historical_id in selected]
    if tuple(hit.historical_id for hit in hits) != tuple(item.historical_id for item in c.evidence):
        raise ReceiptMismatch("evidence_mismatch")
    for item, hit in zip(c.evidence, hits, strict=True):
        scope = (str(hit.metadata.department_id), str(hit.metadata.category_id))
        historical_scope = db.execute(
            select(HistoricalGrievance.department_id, HistoricalGrievance.category_id).where(
                HistoricalGrievance.id == str(item.historical_id)
            )
        ).one_or_none()
        if historical_scope != scope or scope != (grievance.department_id, grievance.category_id):
            raise ReceiptMismatch("evidence_mismatch")
        provenance = hit.provenance
        if (
            provenance.dataset,
            provenance.dataset_version,
            provenance.policy_version,
            provenance.document_revision,
            hit.sanitized_digest,
        ) != (
            domain.dataset,
            spec.dataset_version,
            spec.policy_version,
            item.document_revision,
            item.sanitized_digest,
        ):
            raise ReceiptMismatch("evidence_mismatch")
        approval = db.get(
            HistoricalApprovalRevision, str(item.document_revision), populate_existing=True
        )
        if approval is None or approval.status != "approved" or approval.active_slot != 1:
            raise ReceiptMismatch("no_eligible_history")
        binding = (domain.id, str(item.historical_id), item.sanitized_digest)
        if (approval.domain_id, approval.historical_id, approval.digest) != binding or (
            approval.dataset_version,
            approval.policy_version,
        ) != (spec.dataset_version, spec.policy_version):
            raise ReceiptMismatch("evidence_mismatch")
        attestation = db.get(
            ResolutionAttestation, str(item.attestation_revision), populate_existing=True
        )
        if attestation is None or attestation.status != "approved" or attestation.active_slot != 1:
            raise ReceiptMismatch("resolution_unverified")
        if (
            attestation.domain_id,
            attestation.historical_id,
            attestation.digest,
        ) != binding or attestation.document_revision != approval.id:
            raise ReceiptMismatch("evidence_mismatch")
        if require_review and not witnessed(
            db,
            domain.dataset,
            db.get(HistoricalGrievance, approval.historical_id),
            approval,
            attestation.id,
        ):
            raise ReceiptMismatch("resolution_unverified")


def append_receipt(
    db: Session,
    *,
    decision_id: UUID,
    audit: AuditInput,
    candidate: ReleaseCandidate | None = None,
    searched: GenerationSearch | None = None,
) -> None:
    """Flush only, in the caller's transaction. No commit, public result, or retry."""
    if not db.in_transaction() or type(decision_id) is not UUID:
        raise ReceiptMismatch("invalid_receipt")
    if audit.action != "rag.recommendation":
        raise ReceiptMismatch("invalid_audit")
    denied = audit.outcome == "denied"
    advisory = audit.outcome == "advisory"
    if advisory != (candidate is not None) or advisory != (searched is not None):
        raise ReceiptMismatch("invalid_receipt")
    receipt = ReleaseReceipt(
        decision_id=str(decision_id),
        actor_id=audit.actor_id,
        outcome=audit.outcome,
        grievance_id=None if denied else audit.target_id,
    )
    if candidate is not None and searched is not None:
        if (candidate.decision_id, str(candidate.actor_id), str(candidate.grievance_id)) != (
            decision_id,
            audit.actor_id,
            audit.target_id,
        ):
            raise ReceiptMismatch("evidence_mismatch")
        validate_candidate(db, candidate, searched)
        receipt.domain_id = str(candidate.domain_id)
        receipt.domain_epoch = candidate.domain_epoch
        receipt.generation_id = str(candidate.generation_id)
        receipt.grievance_version = candidate.grievance_version
        receipt.actor_version = candidate.actor_version
        receipt.projection_revision = str(candidate.projection_revision)
        receipt.projection_digest = candidate.projection_digest
    receipt.audit_event_id = append_audit(db, audit).id
    db.add(receipt)
    db.flush()
    if candidate is not None:
        for position, item in enumerate(candidate.evidence, 1):
            db.add(
                ReceiptEvidence(
                    decision_id=receipt.decision_id,
                    position=position,
                    domain_id=receipt.domain_id,
                    outcome="advisory",
                    historical_id=str(item.historical_id),
                    document_revision=str(item.document_revision),
                    digest=item.sanitized_digest,
                    attestation_revision=str(item.attestation_revision),
                )
            )
        db.flush()
