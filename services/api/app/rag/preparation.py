"""Internal preparation for the isolated fictional finalizer. No release locks or writes."""

from dataclasses import dataclass
from uuid import UUID

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import (
    ActorAuthorizationVersion,
    HistoricalApprovalRevision,
    QueryProjectionRevision,
    ReleaseDomain,
    ReleaseGeneration,
    ResolutionAttestation,
)
from app.models.rag_release import GenerationIntegrity
from app.rag.contracts import MAX_TOP_K, MetadataFilter, RAGError, VectorQuery
from app.rag.embeddings import validate_vector
from app.rag.integrated import ApprovedQueryProjection, IntegratedRecommendations, eligible_hits
from app.rag.release import (
    ReleaseCandidate,
    SelectedEvidence,
    generation_matches,
    integrity_matches,
)
from app.rag.safety import StaffScope, staff_scope
from app.rag.vector_store import GenerationSearch


class RevisionedProjection(ApprovedQueryProjection):
    domain_id: UUID
    domain_epoch: int = Field(gt=0)
    revision: UUID


@dataclass(frozen=True)
class Prepared:
    candidate: ReleaseCandidate
    searched: GenerationSearch
    scope: StaffScope


@dataclass(frozen=True)
class Withheld:
    outcome: str
    reason: str


DENIED = Withheld("denied", "resource_unavailable")
UNAVAILABLE = Withheld("unavailable", "authority_unavailable")
STALE = Withheld("unavailable", "consistency_retry_exhausted")


class StaleCandidate(Exception):
    """Rollback and prepare again from current authority."""


def prepare(
    db: Session,
    backend: IntegratedRecommendations,
    actor_id: UUID,
    grievance_id: UUID,
    decision_id: UUID,
    top_k: int,
) -> Prepared | Withheld:
    try:
        scope = staff_scope(db, str(actor_id), grievance_id)
    except DomainError:
        return DENIED
    spec = backend.spec
    if (
        spec.dataset == "official_historical" and not backend.embedder.verified_local
    ) or spec.model != backend.embedder.model:
        return Withheld("unavailable", "generation_incompatible")
    domain = db.scalar(select(ReleaseDomain).where(ReleaseDomain.dataset == spec.dataset))
    actor = db.get(ActorAuthorizationVersion, str(actor_id))
    if domain is None or actor is None:
        return UNAVAILABLE
    if domain.status != "enabled":
        return Withheld("unavailable", "domain_not_ready")
    projection = db.scalar(
        select(QueryProjectionRevision).where(
            QueryProjectionRevision.domain_id == domain.id,
            QueryProjectionRevision.grievance_id == str(grievance_id),
            QueryProjectionRevision.active_slot == 1,
            QueryProjectionRevision.status == "approved",
        )
    )
    if projection is None:
        return Withheld("insufficient_evidence", "projection_unapproved")
    active = db.scalar(
        select(ReleaseGeneration).where(
            ReleaseGeneration.domain_id == domain.id, ReleaseGeneration.active_slot == 1
        )
    )
    if active is None:
        return Withheld("unavailable", "generation_incompatible")
    seal = db.get(GenerationIntegrity, active.id)
    if seal is None:
        return Withheld("unavailable", "generation_incompatible")
    raw = backend.query_projection(grievance_id)
    if not isinstance(raw, RevisionedProjection):
        return UNAVAILABLE
    p = RevisionedProjection.model_validate(raw.model_dump())
    if p.status != "approved":
        return Withheld("insufficient_evidence", "projection_unapproved")
    if (
        str(p.domain_id),
        p.domain_epoch,
        str(p.revision),
        p.grievance_id,
        p.grievance_version,
        p.policy_version,
        p.sanitized_digest,
    ) != (
        domain.id,
        domain.epoch,
        projection.id,
        grievance_id,
        scope.version,
        spec.policy_version,
        projection.digest,
    ) or (
        projection.policy_version != p.policy_version
        or projection.grievance_version != scope.version
    ):
        raise StaleCandidate
    if type(top_k) is not int or not 1 <= top_k <= MAX_TOP_K:
        return Withheld("unavailable", "adapter_unavailable")

    # The projection validator hashes exactly this normalized string. E5 adds its query prefix.
    def approved_query() -> VectorQuery:
        return VectorQuery(
            embedding=validate_vector(
                backend.embedder.embed_query(p.sanitized_text), spec.model.dimensions
            ),
            filters=MetadataFilter(
                category_id=scope.category_id, department_id=scope.department_id
            ),
            top_k=top_k,
        )

    try:
        raw_search = backend.store.search_published(
            spec, approved_query, trusted_sha256=seal.artifact_sha256
        )
        searched = GenerationSearch.model_validate(raw_search.model_dump())
        if (
            not integrity_matches(seal, searched.generation)
            or searched.generation.spec != spec
            or not generation_matches(active, searched.generation, domain.id)
        ):
            return Withheld("unavailable", "generation_incompatible")
        if len(searched.hits) > min(top_k, searched.generation.count) or len(
            {hit.historical_id for hit in searched.hits}
        ) != len(searched.hits):
            return Withheld("unavailable", "adapter_unavailable")
        hits = eligible_hits(db, scope, searched, backend.authority, require_complete=True)
    except RAGError as exc:
        reason = (
            "generation_incompatible" if exc.code == "incompatible_index" else "adapter_unavailable"
        )
        return Withheld("unavailable", reason)
    if not hits:
        return Withheld("insufficient_evidence", "no_eligible_history")
    evidence = []
    approved_history = False
    for hit in hits:
        doc = db.get(HistoricalApprovalRevision, str(hit.provenance.document_revision))
        if doc is None or doc.status != "approved" or doc.active_slot != 1:
            continue
        if (
            doc.domain_id,
            doc.historical_id,
            doc.digest,
            doc.dataset_version,
            doc.policy_version,
        ) != (
            domain.id,
            str(hit.historical_id),
            hit.sanitized_digest,
            spec.dataset_version,
            spec.policy_version,
        ):
            return UNAVAILABLE
        approved_history = True
        att = db.scalar(
            select(ResolutionAttestation.id).where(
                ResolutionAttestation.domain_id == domain.id,
                ResolutionAttestation.historical_id == doc.historical_id,
                ResolutionAttestation.document_revision == doc.id,
                ResolutionAttestation.digest == doc.digest,
                ResolutionAttestation.status == "approved",
                ResolutionAttestation.active_slot == 1,
            )
        )
        if att is not None:
            evidence.append(
                SelectedEvidence(
                    historical_id=hit.historical_id,
                    document_revision=UUID(doc.id),
                    sanitized_digest=doc.digest,
                    attestation_revision=UUID(att),
                )
            )
    if not evidence:
        return Withheld(
            "insufficient_evidence",
            "resolution_unverified" if approved_history else "no_eligible_history",
        )
    return Prepared(
        ReleaseCandidate(
            decision_id=decision_id,
            actor_id=actor_id,
            grievance_id=grievance_id,
            grievance_version=scope.version,
            actor_version=actor.version,
            domain_id=p.domain_id,
            domain_epoch=p.domain_epoch,
            projection_revision=p.revision,
            projection_digest=p.sanitized_digest,
            generation_id=searched.generation.id,
            evidence=tuple(evidence),
        ),
        searched,
        scope,
    )
