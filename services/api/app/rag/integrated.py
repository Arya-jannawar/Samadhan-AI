"""Sealed recommendation path for the local index. The application leaves it disabled."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models import ImportRun
from app.rag.contracts import (
    ApprovedText,
    Contract,
    Identifier,
    IndexSpec,
    MetadataFilter,
    RAGError,
    RecommendationResult,
    VectorQuery,
)
from app.rag.embeddings import E5Embedder, validate_vector
from app.rag.preprocessing import (
    ApprovalAuthority,
    Digest,
    content_digest,
    reviewed_index_document,
    validate_snapshot,
)
from app.rag.recommendations import verified_recommendation
from app.rag.safety import StaffScope, staff_scope
from app.rag.vector_store import GenerationSearch, LocalVectorStore, SealedHit


class ApprovedQueryProjection(Contract):
    grievance_id: UUID
    grievance_version: Annotated[int, Field(ge=1)]
    policy_version: Identifier
    status: Literal["approved", "revoked"]
    sanitized_text: ApprovedText
    sanitized_digest: Digest

    @model_validator(mode="after")
    def verify_digest(self):
        if content_digest(self.sanitized_text) != self.sanitized_digest:
            raise ValueError("Query projection digest mismatch")
        return self


def eligible_hits(
    session: Session,
    scope: StaffScope,
    result: GenerationSearch,
    authority: ApprovalAuthority,
    *,
    require_complete: bool = False,
) -> tuple[SealedHit, ...]:
    snapshot = authority.current()
    if require_complete and snapshot.manifest_digest() != result.generation.manifest_sha256:
        raise ValueError("Generation approval manifest changed")
    spec = result.generation.spec
    if not snapshot.complete or (
        snapshot.dataset,
        snapshot.dataset_version,
        snapshot.policy_version,
    ) != (spec.dataset, spec.dataset_version, spec.policy_version):
        if require_complete:
            raise ValueError("Incomplete or incompatible approval authority")
        return ()
    validate_snapshot(session, snapshot, spec)
    approvals = {item.historical_id: item for item in snapshot.approvals}
    allowed = []
    for hit in result.hits:
        entry = approvals.get(hit.historical_id)
        if entry is None or (
            entry.provenance != hit.provenance
            or entry.metadata != hit.metadata
            or hit.metadata.category_id != scope.category_id
            or hit.metadata.department_id != scope.department_id
            or entry.sanitized_digest != hit.sanitized_digest
            or not any(field.code == "verified_resolution" for field in entry.fields)
            or reviewed_index_document(session, entry) is None
        ):
            continue
        allowed.append(hit)
    return tuple(allowed)


@dataclass(frozen=True)
class IntegratedRecommendations:
    spec: IndexSpec
    embedder: E5Embedder
    store: LocalVectorStore
    authority: ApprovalAuthority
    # This resolver receives only an opaque ID. It has no writable SQL session.
    query_projection: Callable[[UUID], ApprovedQueryProjection | None]

    def run(
        self,
        session: Session,
        actor_id: str,
        grievance_id: UUID,
        top_k: int,
        *,
        fictional_test: bool = False,
    ) -> RecommendationResult:
        scope = staff_scope(session, actor_id, grievance_id)
        if (
            session.scalar(select(ImportRun.id).limit(1)) is not None
            or not fictional_test
            or self.spec.dataset != "fictional_fixture"
            or self.spec.model != self.embedder.model
        ):
            return RecommendationResult(status="unavailable", error="incompatible_index")
        try:
            raw = self.query_projection(grievance_id)
            projection = ApprovedQueryProjection.model_validate(raw.model_dump()) if raw else None
            if (
                projection is None
                or projection.status != "approved"
                or projection.grievance_id != grievance_id
                or projection.grievance_version != scope.version
                or projection.policy_version != self.spec.policy_version
            ):
                return verified_recommendation(())
            vector = validate_vector(
                self.embedder.embed_query(projection.sanitized_text), self.spec.model.dimensions
            )
            query = VectorQuery(
                embedding=vector,
                top_k=top_k,
                filters=MetadataFilter(
                    category_id=scope.category_id, department_id=scope.department_id
                ),
            )
            result = self.store.search_published(self.spec, query)
            if result.generation.spec != self.spec:
                return RecommendationResult(status="unavailable", error="incompatible_index")
            hits = eligible_hits(session, scope, result, self.authority)
            latest = self.query_projection(grievance_id)
            if latest != projection:
                return verified_recommendation(())
            # Recheck selected rows and live generation after the projection lookup.
            selected = GenerationSearch(generation=result.generation, hits=hits)
            hits = eligible_hits(session, scope, selected, self.authority)
            if self.store.current() != result.generation:
                return RecommendationResult(status="unavailable", error="incompatible_index")
        except RAGError as exc:
            return RecommendationResult(status="unavailable", error=exc.code)
        except Exception:
            return RecommendationResult(status="unavailable", error="adapter_unavailable")

        if staff_scope(session, actor_id, grievance_id) != scope:
            raise DomainError("resource_unavailable", "Resource unavailable", 404)
        return verified_recommendation(tuple(hit.historical_id for hit in hits))
