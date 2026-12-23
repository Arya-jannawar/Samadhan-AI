"""Nonpersistent, fictional-only vector adapter for contract tests."""

from math import fsum, hypot
from uuid import UUID

from app.rag.contracts import (
    Embedding,
    IndexedDocument,
    IndexHealth,
    IndexSpec,
    RAGError,
    VectorHit,
    VectorQuery,
)


def _unit(vector: Embedding, dimensions: int) -> Embedding:
    if len(vector) != dimensions:
        raise RAGError("invalid_input")
    scale = max(map(abs, vector))
    if scale == 0:
        raise RAGError("invalid_input")
    scaled = tuple(value / scale for value in vector)
    length = hypot(*scaled)
    return tuple(value / length for value in scaled)


class FictionalInMemoryIndex:
    """Single-index fixture adapter. Never configure it for production data."""

    def __init__(self) -> None:
        self._spec: IndexSpec | None = None
        self._entries: dict[UUID, tuple[IndexedDocument, Embedding]] = {}

    def create(self, spec: IndexSpec) -> None:
        if spec.dataset != "fictional_fixture":
            raise RAGError("invalid_input")
        if self._spec is not None and spec != self._spec:
            raise RAGError("incompatible_index")
        self._spec = spec

    def _require(self, spec: IndexSpec) -> None:
        if self._spec is None:
            raise RAGError("not_ready")
        if self._spec != spec:
            raise RAGError("incompatible_index")

    def upsert(self, spec: IndexSpec, documents: tuple[IndexedDocument, ...]) -> None:
        self._require(spec)
        staged: dict[UUID, tuple[IndexedDocument, Embedding]] = {}
        for document in documents:
            provenance = document.provenance
            if (
                provenance.dataset != spec.dataset
                or provenance.dataset_version != spec.dataset_version
                or provenance.policy_version != spec.policy_version
                or document.historical_id in staged
            ):
                raise RAGError("invalid_input")
            staged[document.historical_id] = (
                document,
                _unit(document.embedding, spec.model.dimensions),
            )
        self._entries.update(staged)

    def search(self, spec: IndexSpec, query: VectorQuery) -> tuple[VectorHit, ...]:
        self._require(spec)
        unit = _unit(query.embedding, spec.model.dimensions)
        hits = []
        for document, vector in self._entries.values():
            if document.metadata.department_id != query.filters.department_id:
                continue
            if (
                query.filters.category_id is not None
                and document.metadata.category_id != query.filters.category_id
            ):
                continue
            score = fsum(a * b for a, b in zip(unit, vector, strict=True))
            hits.append(
                VectorHit(
                    historical_id=document.historical_id,
                    metadata=document.metadata,
                    provenance=document.provenance,
                    similarity=max(-1.0, min(1.0, score)),
                )
            )
        hits.sort(key=lambda hit: (-hit.similarity, hit.historical_id))
        return tuple(hits[: query.top_k])

    def health(self) -> IndexHealth:
        if self._spec is None:
            return IndexHealth(status="not_ready", error="not_ready")
        return IndexHealth(status="ready", spec=self._spec)
