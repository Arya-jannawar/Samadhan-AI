"""Sealed recommendation path for the local index. The application leaves it disabled."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.rag.contracts import (
    ApprovedText,
    Contract,
    Identifier,
    IndexSpec,
    MetadataFilter,
    RAGError,
    RecommendationResult,
    RetrievalResult,
    RetrievedEvidence,
    VectorQuery,
)
from app.rag.embeddings import E5Embedder, validate_vector
from app.rag.preprocessing import (
    ApprovalAuthority,
    Digest,
    approved_document,
    content_digest,
    validate_snapshot,
)
from app.rag.recommendations import recommend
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


def _eligible(
    session: Session, scope: StaffScope, result: GenerationSearch, authority: ApprovalAuthority
) -> tuple[SealedHit, ...]:
    snapshot = authority.current()
    spec = result.generation.spec
    if not snapshot.complete or (
        snapshot.dataset,
        snapshot.dataset_version,
        snapshot.policy_version,
    ) != (spec.dataset, spec.dataset_version, spec.policy_version):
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
            or approved_document(session, entry) is None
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
        expected = "fictional_fixture" if fictional_test else "official_historical"
        if (
            self.spec.dataset != expected
            or self.spec.model != self.embedder.model
            or (not fictional_test and not self.embedder.verified_local)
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
                return _insufficient(session)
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
            hits = _eligible(session, scope, result, self.authority)
            latest = self.query_projection(grievance_id)
            if latest != projection:
                return _insufficient(session)
            # Recheck selected rows and live generation after the projection lookup.
            selected = GenerationSearch(generation=result.generation, hits=hits)
            hits = _eligible(session, scope, selected, self.authority)
            if self.store.current() != result.generation:
                return RecommendationResult(status="unavailable", error="incompatible_index")
        except RAGError as exc:
            return RecommendationResult(status="unavailable", error=exc.code)
        except Exception:
            return RecommendationResult(status="unavailable", error="adapter_unavailable")

        if staff_scope(session, actor_id, grievance_id) != scope:
            raise DomainError("resource_unavailable", "Resource unavailable", 404)
        if not hits:
            return _insufficient(session)
        evidence = tuple(
            RetrievedEvidence(
                historical_id=hit.historical_id,
                metadata=hit.metadata,
                provenance=hit.provenance,
                index_version=result.generation.spec.index_version,
            )
            for hit in hits
        )
        # Each selected row has an approved resolution field on the verified digest.
        return recommend(session, RetrievalResult(status="ok", evidence=evidence), lambda *_: True)


def _insufficient(session: Session) -> RecommendationResult:
    return recommend(session, RetrievalResult(status="no_evidence"), None)
