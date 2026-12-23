"""Immutable local vector generations with an atomically replaced active pointer."""

import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
from uuid import UUID, uuid4

from pydantic import Field

from app.rag.contracts import (
    ApprovedMetadata,
    Contract,
    IndexHealth,
    IndexSpec,
    RAGError,
    SourceProvenance,
    VectorHit,
    VectorQuery,
)
from app.rag.embeddings import validate_vector
from app.rag.preprocessing import Digest
from app.rag.storage_paths import read_snapshot, safe_path

MAX_ROWS = 10_000

if TYPE_CHECKING:
    from app.rag.sqlite_storage import SQLiteGenerationStorage


class Generation(Contract):
    id: UUID
    spec: IndexSpec
    count: int = Field(ge=0, le=MAX_ROWS)
    manifest_sha256: Digest | None = None
    artifact_sha256: Digest | None = None


class SealedHit(VectorHit):
    sanitized_digest: Digest


class GenerationSearch(Contract):
    generation: Generation
    hits: tuple[SealedHit, ...]


class VectorRow(Contract):
    historical_id: UUID
    metadata: ApprovedMetadata
    provenance: SourceProvenance
    sanitized_digest: Digest
    embedding: tuple[float, ...]


class GenerationStorage(Protocol):
    def build(self, path: Path, rows: tuple[VectorRow, ...]) -> None: ...
    def search(self, path: Path, query: VectorQuery) -> tuple[SealedHit, ...]: ...


@contextmanager
def _writer(path: Path) -> Iterator[None]:
    # OS-owned locks are released on exit or process death. Keep the lock file.
    safe_path(path, missing_leaf=True, regular_file=True)
    with path.open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RAGError("adapter_unavailable") from None
        yield


class LocalVectorStore:
    def __init__(
        self, root: Path, storage: "GenerationStorage | SQLiteGenerationStorage | None" = None
    ):
        if storage is None:
            from app.rag.sqlite_storage import SQLiteGenerationStorage

            storage = SQLiteGenerationStorage()
        self.root = safe_path(root)
        if not self.root.is_dir():
            raise ValueError("Index root must be a directory")
        self._storage = storage
        self._last_build: Generation | None = None

    def require_staged(self, generation: Generation) -> None:
        """Registration must receive the builder's handoff, never a reconstructed pointer."""
        if not generation.artifact_sha256 or self._last_build != generation:
            raise ValueError("Trusted SQLite build required")

    def current(self) -> Generation | None:
        pointer = safe_path(self.root / "active.json", missing_leaf=True, regular_file=True)
        try:
            encoded = read_snapshot(pointer, 8192)
        except FileNotFoundError:
            return None
        generation = Generation.model_validate_json(encoded)
        path = self._directory(generation)
        marker = safe_path(path / "generation.json", regular_file=True)
        if Generation.model_validate_json(read_snapshot(marker, 8192)) != generation.model_copy(
            update={"artifact_sha256": None}
        ):
            raise ValueError("Generation marker mismatch")
        return generation

    def _directory(self, generation: Generation) -> Path:
        return safe_path(self.root / generation.id.hex)

    def publish(
        self,
        spec: IndexSpec,
        rows: tuple[VectorRow, ...],
        *,
        previous: Generation | None,
        revalidate: Callable[[], None],
        manifest_sha256: Digest | None = None,
    ) -> Generation:
        try:
            if len(rows) > MAX_ROWS or len({row.historical_id for row in rows}) != len(rows):
                raise ValueError("Invalid snapshot rows")
            for row in rows:
                if (
                    row.provenance.dataset,
                    row.provenance.dataset_version,
                    row.provenance.policy_version,
                ) != (
                    spec.dataset,
                    spec.dataset_version,
                    spec.policy_version,
                ):
                    raise ValueError("Row provenance conflicts with generation")
                validate_vector(row.embedding, spec.model.dimensions)
            with _writer(self.root / "writer.lock"):
                if self.current() != previous:
                    raise RAGError("incompatible_index")
                generation = Generation(
                    id=uuid4(), spec=spec, count=len(rows), manifest_sha256=manifest_sha256
                )
                stage = safe_path(self.root / generation.id.hex, missing_leaf=True)
                stage.mkdir()
                _write_new(stage / "generation.json", generation.model_dump_json())
                from app.rag.sqlite_storage import SQLiteGenerationStorage, verified_bytes

                if isinstance(self._storage, SQLiteGenerationStorage):
                    digest = self._storage.build_image(stage, generation, rows)
                    generation = generation.model_copy(update={"artifact_sha256": digest})
                else:
                    self._storage.build(stage, rows)
                # Recheck authority after staging, immediately before publication.
                revalidate()
                marker = read_snapshot(stage / "generation.json", 8192)
                if Generation.model_validate_json(marker) != generation.model_copy(
                    update={"artifact_sha256": None}
                ):
                    raise ValueError("Staged descriptor changed")
                if generation.artifact_sha256:
                    verified_bytes(stage, generation)
                pending = self.root / f"{generation.id.hex}.pointer"
                _write_new(pending, generation.model_dump_json())
                os.replace(
                    pending,
                    safe_path(self.root / "active.json", missing_leaf=True, regular_file=True),
                )
                self._last_build = generation
                return generation
        except RAGError:
            raise
        except Exception:
            raise RAGError("adapter_unavailable") from None

    def health(self) -> IndexHealth:
        from app.rag.sqlite_storage import SQLiteGenerationStorage, verified_bytes

        try:
            current = self.current()
            if current is not None and isinstance(self._storage, SQLiteGenerationStorage):
                verified_bytes(self._directory(current), current)
        except Exception:
            return IndexHealth(status="unavailable", error="adapter_unavailable")
        if current is None:
            return IndexHealth(status="not_ready", error="not_ready")
        return IndexHealth(status="ready", spec=current.spec)

    def search_published(
        self,
        spec: IndexSpec,
        query: VectorQuery | Callable[[], VectorQuery],
        *,
        trusted_sha256: str | None = None,
    ) -> GenerationSearch:
        try:
            generation = self.current()
            if generation is None:
                raise RAGError("not_ready")
            if generation.spec != spec:
                raise RAGError("incompatible_index")
            from app.rag.sqlite_storage import SQLiteGenerationStorage, verified_database

            if trusted_sha256 is not None and (
                generation.artifact_sha256 != trusted_sha256
                or not isinstance(self._storage, SQLiteGenerationStorage)
            ):
                raise RAGError("incompatible_index")
            if isinstance(self._storage, SQLiteGenerationStorage):
                with verified_database(self._directory(generation), generation) as snapshot:
                    query = query() if callable(query) else query
                    hits = self._storage.search_database(snapshot, generation, query)
            else:
                if callable(query):
                    raise RAGError("incompatible_index")
                validate_vector(query.embedding, spec.model.dimensions)
                hits = self._storage.search(self._directory(generation), query)
            if (
                type(hits) is not tuple
                or len(hits) > min(query.top_k, generation.count)
                or any(type(hit) is not SealedHit for hit in hits)
            ):
                raise RAGError("invalid_adapter_output")
            checked = tuple(
                SealedHit.model_validate(hit.model_dump(warnings=False)) for hit in hits
            )
            if len({hit.historical_id for hit in checked}) != len(checked):
                raise RAGError("invalid_adapter_output")
            for hit in checked:
                if (
                    hit.metadata.department_id != query.filters.department_id
                    or (
                        query.filters.category_id is not None
                        and hit.metadata.category_id != query.filters.category_id
                    )
                    or (
                        hit.provenance.dataset,
                        hit.provenance.dataset_version,
                        hit.provenance.policy_version,
                    )
                    != (spec.dataset, spec.dataset_version, spec.policy_version)
                ):
                    raise RAGError("invalid_adapter_output")
            return GenerationSearch(
                generation=generation,
                hits=tuple(sorted(checked, key=lambda hit: (-hit.similarity, hit.historical_id))),
            )
        except RAGError:
            raise
        except Exception:
            raise RAGError("adapter_unavailable") from None


def _write_new(path: Path, content: str) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())


class ChromaStorage:
    """Local vectors only. Inject a client factory for dependency-independent tests."""

    def __init__(self, client_factory=None):
        self._client_factory = client_factory

    def _client(self, path: Path):
        if self._client_factory is not None:
            return self._client_factory(str(path))
        import chromadb
        from chromadb.config import Settings

        return chromadb.PersistentClient(
            path=str(path), settings=Settings(anonymized_telemetry=False)
        )

    def build(self, path: Path, rows: tuple[VectorRow, ...]) -> None:
        collection = self._client(path).create_collection(
            "historical", embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
        )
        for start in range(0, len(rows), 128):
            batch = rows[start : start + 128]
            collection.upsert(
                ids=[str(row.historical_id) for row in batch],
                embeddings=[list(row.embedding) for row in batch],
                metadatas=[
                    {
                        **row.metadata.model_dump(mode="json"),
                        **row.provenance.model_dump(mode="json"),
                        "sanitized_digest": row.sanitized_digest,
                    }
                    for row in batch
                ],
            )
        if collection.count() != len(rows):
            raise RAGError("adapter_unavailable")

    def search(self, path: Path, query: VectorQuery) -> tuple[SealedHit, ...]:
        collection = self._client(path).get_collection("historical", embedding_function=None)
        count = collection.count()
        if type(count) is not int or not 0 <= count <= MAX_ROWS:
            raise RAGError("invalid_adapter_output")
        if not count:
            return ()
        where = {"department_id": str(query.filters.department_id)}
        category = query.filters.category_id
        if category is not None:
            where = {"$and": [where, {"category_id": str(category)}]}
        data = collection.query(
            query_embeddings=[list(query.embedding)],
            where=where,
            n_results=count,
            include=["metadatas", "distances"],
        )
        try:
            (ids,) = data["ids"]
            (metadatas,) = data["metadatas"]
            (distances,) = data["distances"]
            if not (len(ids) == len(metadatas) == len(distances) <= count):
                raise ValueError("Invalid Chroma batch")
            hits = []
            for key, meta, distance in zip(ids, metadatas, distances, strict=True):
                if type(distance) not in (float, int) or not 0 <= distance <= 2:
                    raise ValueError("Invalid Chroma distance")
                if set(meta) != {
                    "category_id",
                    "department_id",
                    "dataset",
                    "dataset_version",
                    "document_revision",
                    "policy_version",
                    "sanitized_digest",
                }:
                    raise ValueError("Unexpected Chroma metadata")
                values = {
                    "historical_id": key,
                    "metadata": {field: meta[field] for field in ("category_id", "department_id")},
                    "provenance": {
                        field: meta[field]
                        for field in (
                            "dataset",
                            "dataset_version",
                            "document_revision",
                            "policy_version",
                        )
                    },
                    "sanitized_digest": meta["sanitized_digest"],
                    "similarity": 1.0 - distance,
                }
                hit = SealedHit.model_validate_json(json.dumps(values, allow_nan=False))
                if (
                    key != str(hit.historical_id)
                    or meta["department_id"] != str(query.filters.department_id)
                    or meta["category_id"] != str(hit.metadata.category_id)
                    or (category is not None and hit.metadata.category_id != category)
                ):
                    raise ValueError("Unexpected Chroma identifiers")
                hits.append(hit)
            if len({hit.historical_id for hit in hits}) != len(hits):
                raise ValueError("Duplicate Chroma identifier")
            return tuple(
                sorted(hits, key=lambda hit: (-hit.similarity, hit.historical_id))[: query.top_k]
            )
        except (AttributeError, KeyError, TypeError, ValueError):
            raise RAGError("invalid_adapter_output") from None
