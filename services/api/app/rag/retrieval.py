"""Track A retrieval. Local adapters and trusted approvals are supplied by integration."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.rag.contracts import (
    MAX_TOP_K,
    Contract,
    EmbeddingModel,
    EmbeddingProvider,
    IndexHealth,
    IndexSpec,
    MetadataFilter,
    RetrievalQuery,
    RetrievalResult,
    VectorHit,
    VectorIndexAdapter,
    VectorQuery,
)
from app.rag.safety import ApprovalLookup, staff_scope, verify_hits

T = TypeVar("T", bound=Contract)
# The resolver receives only the category ID. It supplies a vetted local label.
QueryLabelLookup = Callable[[Session, UUID], str | None]


def _checked(schema: type[T], value: object) -> T:
    if type(value) is not schema:
        raise ValueError("Unexpected adapter response")
    # Revalidate even a constructed Pydantic model.
    return schema.model_validate(value.model_dump(warnings=False))


@dataclass(frozen=True)
class RetrievalBackend:
    spec: IndexSpec
    embedder: EmbeddingProvider
    index: VectorIndexAdapter
    approval: ApprovalLookup
    query_label: QueryLabelLookup
    max_top_k: int = MAX_TOP_K

    def retrieve(
        self,
        session: Session,
        actor_id: str,
        grievance_id: UUID,
        top_k: int,
        *,
        fictional_test: bool = False,
    ) -> RetrievalResult:
        scope = staff_scope(session, actor_id, grievance_id)
        expected_dataset = "fictional_fixture" if fictional_test else "official_historical"
        if self.spec.dataset != expected_dataset:
            return RetrievalResult(status="unavailable", error="incompatible_index")
        # The v1 index interface cannot attest to searched generation or content.
        if not fictional_test:
            return RetrievalResult(status="unavailable", error="not_ready")
        if (
            type(self.max_top_k) is not int
            or not 1 <= self.max_top_k <= MAX_TOP_K
            or type(top_k) is not int
            or not 1 <= top_k <= self.max_top_k
        ):
            raise DomainError("invalid_top_k", "Invalid retrieval limit", 422)

        try:
            label = self.query_label(session, scope.category_id)
        except Exception:
            return RetrievalResult(status="unavailable", error="adapter_unavailable")
        if label is None:
            return RetrievalResult(status="no_evidence")
        try:
            request = RetrievalQuery(
                grievance_id=grievance_id,
                approved_query_text=label,
                filters=MetadataFilter(
                    department_id=scope.department_id, category_id=scope.category_id
                ),
                top_k=top_k,
            )
        except ValidationError:
            return RetrievalResult(status="unavailable", error="invalid_adapter_output")

        result = self._search(request)
        if isinstance(result, RetrievalResult):
            return result
        if staff_scope(session, actor_id, grievance_id) != scope:
            raise DomainError("resource_unavailable", "Resource unavailable", 404)
        try:
            evidence = verify_hits(session, scope, result, self.spec.index_version, self.approval)
        except Exception:
            return RetrievalResult(status="unavailable", error="adapter_unavailable")
        if staff_scope(session, actor_id, grievance_id) != scope:
            raise DomainError("resource_unavailable", "Resource unavailable", 404)
        return RetrievalResult(status="ok" if evidence else "no_evidence", evidence=evidence)

    def _search(self, request: RetrievalQuery) -> tuple[VectorHit, ...] | RetrievalResult:
        try:
            raw_health = self.index.health()
            raw_model = self.embedder.model
        except Exception:
            return RetrievalResult(status="unavailable", error="adapter_unavailable")
        try:
            health = _checked(IndexHealth, raw_health)
            model = _checked(EmbeddingModel, raw_model)
        except (TypeError, ValueError):
            return RetrievalResult(status="unavailable", error="invalid_adapter_output")
        if health.status != "ready":
            return RetrievalResult(status="unavailable", error=health.error)
        if health.spec != self.spec or model != self.spec.model:
            return RetrievalResult(status="unavailable", error="incompatible_index")

        try:
            batch = self.embedder.embed((request.approved_query_text,))
        except Exception:
            return RetrievalResult(status="unavailable", error="adapter_unavailable")
        try:
            if type(batch) is not tuple or len(batch) != 1:
                raise ValueError("Invalid embedding batch")
            query = VectorQuery(embedding=batch[0], filters=request.filters, top_k=request.top_k)
            if len(query.embedding) != model.dimensions or not any(query.embedding):
                raise ValueError("Invalid query vector")
        except (TypeError, ValueError):
            return RetrievalResult(status="unavailable", error="invalid_adapter_output")

        try:
            raw_hits = self.index.search(self.spec, query)
        except Exception:
            return RetrievalResult(status="unavailable", error="adapter_unavailable")
        try:
            if type(raw_hits) is not tuple or len(raw_hits) > request.top_k:
                raise ValueError("Invalid result batch")
            hits = tuple(_checked(VectorHit, hit) for hit in raw_hits)
            if len({hit.historical_id for hit in hits}) != len(hits):
                raise ValueError("Duplicate result IDs")
            if hits != tuple(sorted(hits, key=lambda hit: (-hit.similarity, hit.historical_id))):
                raise ValueError("Unexpected result order")
        except (TypeError, ValueError):
            return RetrievalResult(status="unavailable", error="invalid_adapter_output")

        return tuple(
            hit
            for hit in hits
            if hit.metadata.category_id == request.filters.category_id
            and hit.metadata.department_id == request.filters.department_id
            and hit.provenance.dataset == self.spec.dataset
            and hit.provenance.dataset_version == self.spec.dataset_version
            and hit.provenance.policy_version == self.spec.policy_version
        )
