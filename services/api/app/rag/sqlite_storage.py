"""Exact, local search over one private SQLite database per published generation."""

import heapq
import math
import os
import sqlite3
import struct
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Literal
from uuid import UUID

from app.rag.contracts import ApprovedMetadata, SourceProvenance, VectorQuery
from app.rag.embeddings import validate_vector
from app.rag.storage_paths import read_snapshot, safe_path
from app.rag.vector_store import Generation, SealedHit, VectorRow

DIMENSIONS = 384
FLOATS = struct.Struct("<384f")
BATCH = 128
NORM_TOLERANCE = 1e-6


ARTIFACT_FORMAT = "sqlite-f32le-v1"
MAX_IMAGE_BYTES = 64 * 1024 * 1024


def verified_bytes(path: Path, generation: Generation) -> bytes:
    if path.name != generation.id.hex or not generation.artifact_sha256:
        raise ValueError("Unsealed SQLite generation")
    data = read_snapshot(path / "vectors.sqlite", MAX_IMAGE_BYTES)
    if sha256(data).hexdigest() != generation.artifact_sha256:
        raise ValueError("Vector artifact integrity mismatch")
    return data


@contextmanager
def verified_database(path: Path, generation: Generation):
    # SQLite reads this owned snapshot. A pathname replacement cannot redirect scoring.
    image = verified_bytes(path, generation)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(image)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA user_version").fetchone() != (1,):
            raise ValueError("Incompatible vector storage format")
        descriptor = db.execute("SELECT value FROM descriptor WHERE singleton=1").fetchone()
        if not descriptor or Generation.model_validate_json(descriptor[0]) != generation.model_copy(
            update={"artifact_sha256": None}
        ):
            raise ValueError("SQLite descriptor mismatch")
        if db.execute("SELECT count(*) FROM vectors").fetchone()[0] != generation.count:
            raise ValueError("SQLite membership mismatch")
        yield db


def _unit(values: tuple[float, ...]) -> tuple[float, ...]:
    vector = validate_vector(values, DIMENSIONS)
    scale = max(map(abs, vector))
    scaled = tuple(item / scale for item in vector)
    length = math.hypot(*scaled)
    return tuple(item / length for item in scaled)


def _uuid(value: str) -> UUID:
    parsed = UUID(value)
    if str(parsed) != value:
        raise ValueError("Invalid UUID encoding")
    return parsed


def _stored(row: VectorRow, generation: Generation) -> tuple:
    row = VectorRow.model_validate(row.model_dump(warnings=False))
    p = row.provenance
    spec = generation.spec
    if (p.dataset, p.dataset_version, p.policy_version) != (
        spec.dataset,
        spec.dataset_version,
        spec.policy_version,
    ):
        raise ValueError("Incompatible provenance")
    blob = FLOATS.pack(*_unit(row.embedding))
    if abs(math.hypot(*FLOATS.unpack(blob)) - 1) > NORM_TOLERANCE:
        raise ValueError("Invalid float32 conversion")
    return (
        str(row.historical_id),
        str(row.metadata.department_id),
        str(row.metadata.category_id),
        str(p.document_revision),
        row.sanitized_digest,
        blob,
    )


def _scores(blobs: list[bytes], query: tuple[float, ...], scorer: str) -> list[float]:
    if any(type(b) is not bytes or len(b) != FLOATS.size for b in blobs):
        raise ValueError("Invalid stored vector")
    if scorer == "numpy":
        import numpy as np

        matrix = (
            np.frombuffer(b"".join(blobs), dtype="<f4").reshape(-1, DIMENSIONS).astype("float64")
        )
        norms = np.linalg.norm(matrix, axis=1)
        if not np.all(np.isfinite(norms) & (np.abs(norms - 1) <= NORM_TOLERANCE)):
            raise ValueError("Invalid stored vector")
        return np.clip((matrix @ query) / norms, -1, 1).tolist()
    scores = []
    for blob in blobs:
        vector = FLOATS.unpack(blob)
        norm = math.hypot(*vector)
        if not math.isfinite(norm) or abs(norm - 1) > NORM_TOLERANCE:
            raise ValueError("Invalid stored vector")
        dot = math.fsum(a * b for a, b in zip(vector, query, strict=True))
        scores.append(max(-1.0, min(1.0, dot / norm)))
    return scores


class SQLiteGenerationStorage:
    def __init__(self, scorer: Literal["numpy", "stdlib"] = "numpy"):
        if scorer not in ("numpy", "stdlib"):
            raise ValueError("Unknown scorer")
        self._scorer = scorer

    def build_image(self, path: Path, generation: Generation, rows: tuple[VectorRow, ...]) -> str:
        if (
            len(rows) != generation.count
            or path.name != generation.id.hex
            or generation.spec.model.dimensions != DIMENSIONS
        ):
            raise ValueError("Incomplete generation")
        target = safe_path(path / "vectors.sqlite", missing_leaf=True, regular_file=True)
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            db.execute("PRAGMA user_version=1")
            db.execute(
                "CREATE TABLE descriptor (singleton INTEGER PRIMARY KEY CHECK(singleton=1), value TEXT NOT NULL) STRICT"
            )
            db.execute("INSERT INTO descriptor VALUES(1,?)", (generation.model_dump_json(),))
            db.execute("""CREATE TABLE vectors (
                id TEXT PRIMARY KEY, department TEXT NOT NULL, category TEXT NOT NULL,
                revision TEXT NOT NULL, digest TEXT NOT NULL CHECK(length(digest)=64),
                vector BLOB NOT NULL CHECK(length(vector)=1536)
            ) STRICT""")
            db.executemany(
                "INSERT INTO vectors VALUES(?,?,?,?,?,?)",
                (
                    _stored(row, generation)
                    for row in sorted(rows, key=lambda item: item.historical_id)
                ),
            )
            db.execute("CREATE INDEX vectors_scope ON vectors(department, category, id)")
            db.commit()
            image = db.serialize()
        if len(image) > MAX_IMAGE_BYTES:
            raise ValueError("Oversized SQLite generation")
        digest = sha256(image).hexdigest()
        with target.open("xb") as output:
            output.write(image)
            output.flush()
            os.fsync(output.fileno())
        return digest

    def search_image(
        self, path: Path, generation: Generation, query: VectorQuery
    ) -> tuple[SealedHit, ...]:
        spec = generation.spec
        query = VectorQuery.model_validate(query.model_dump(warnings=False))
        unit = _unit(query.embedding)
        sql = "SELECT id, department, category, revision, digest, vector FROM vectors WHERE department=?"
        params = [str(query.filters.department_id)]
        if query.filters.category_id is not None:
            sql += " AND category=?"
            params.append(str(query.filters.category_id))
        heap = []
        with verified_database(path, generation) as db:
            cursor = db.execute(sql, params)
            while batch := cursor.fetchmany(BATCH):
                scores = _scores([r[5] for r in batch], unit, self._scorer)
                for row, score in zip(batch, scores, strict=True):
                    identifier = _uuid(row[0])
                    hit = SealedHit(
                        historical_id=identifier,
                        metadata=ApprovedMetadata(
                            department_id=_uuid(row[1]), category_id=_uuid(row[2])
                        ),
                        provenance=SourceProvenance(
                            dataset=spec.dataset,
                            dataset_version=spec.dataset_version,
                            policy_version=spec.policy_version,
                            document_revision=_uuid(row[3]),
                        ),
                        sanitized_digest=row[4],
                        similarity=score,
                    )
                    entry = (score, -identifier.int, hit)
                    if len(heap) < query.top_k:
                        heapq.heappush(heap, entry)
                    elif entry[:2] > heap[0][:2]:
                        heapq.heapreplace(heap, entry)
        return tuple(entry[2] for entry in sorted(heap, reverse=True))
