"""Build complete index generations from the current trusted SQL approval snapshot."""

from typing import Protocol

from sqlalchemy.orm import Session

from app.rag.contracts import Embedding, EmbeddingModel, IndexSpec, RAGError
from app.rag.embeddings import MAX_BATCH, E5Embedder, validate_vector
from app.rag.preprocessing import (
    ApprovalAuthority,
    content_digest,
    reviewed_index_document,
    validate_snapshot,
)
from app.rag.vector_store import Generation, LocalVectorStore, VectorRow


class PassageEmbedder(Protocol):
    @property
    def model(self) -> EmbeddingModel: ...

    def embed_passages(self, texts: tuple[str, ...]) -> tuple[Embedding, ...]: ...


def rebuild(
    session: Session,
    spec: IndexSpec,
    authority: ApprovalAuthority,
    embedder: PassageEmbedder,
    store: LocalVectorStore,
    *,
    previous: Generation | None,
) -> Generation:
    """Stage one complete generation. No writes to the grievance database."""
    try:
        if embedder.model != spec.model:
            raise RAGError("incompatible_index")
        if spec.dataset == "official_historical" and (
            not isinstance(embedder, E5Embedder) or not embedder.verified_local
        ):
            raise RAGError("incompatible_index")
        snapshot = authority.current()
        validate_snapshot(session, snapshot, spec)
        documents = tuple(
            (document, entry.sanitized_digest)
            for entry in snapshot.approvals
            if (document := reviewed_index_document(session, entry)) is not None
        )
        rows = []
        for start in range(0, len(documents), MAX_BATCH):
            batch = documents[start : start + MAX_BATCH]
            vectors = embedder.embed_passages(
                tuple(document.approved_text for document, _ in batch)
            )
            if type(vectors) is not tuple or len(vectors) != len(batch):
                raise RAGError("invalid_adapter_output")
            for (document, digest), vector in zip(batch, vectors, strict=True):
                if content_digest(document.approved_text) != digest:
                    raise RAGError("invalid_input")
                rows.append(
                    VectorRow(
                        historical_id=document.historical_id,
                        metadata=document.metadata,
                        provenance=document.provenance,
                        sanitized_digest=digest,
                        embedding=validate_vector(vector, spec.model.dimensions),
                    )
                )

        def revalidate() -> None:
            if authority.current() != snapshot:
                raise RAGError("incompatible_index")
            validate_snapshot(session, snapshot, spec)
            latest = tuple(
                (document, entry.sanitized_digest)
                for entry in snapshot.approvals
                if (document := reviewed_index_document(session, entry)) is not None
            )
            if latest != documents:
                raise RAGError("incompatible_index")

        return store.publish(
            spec,
            tuple(rows),
            previous=previous,
            revalidate=revalidate,
            manifest_sha256=snapshot.manifest_digest(),
        )
    except RAGError:
        raise
    except Exception:
        raise RAGError("adapter_unavailable") from None
