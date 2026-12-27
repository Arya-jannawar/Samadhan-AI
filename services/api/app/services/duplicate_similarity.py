"""Local scoring over trusted version-bound projections. No complaint or location leaves SQL."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC
from typing import Literal, Protocol
from uuid import UUID

from app.rag.embeddings import E5Embedder
from app.rag.integrated import ApprovedQueryProjection
from app.schemas.duplicates import Similarity


class ApprovedVectors(Protocol):
    """One local model and projection policy per instance. None means no current approved projection."""

    def vector(self, grievance_id: str, version: int) -> tuple[float, ...] | None: ...


class DuplicateProjection(ApprovedQueryProjection):
    purpose: Literal["duplicate_detection"]


@dataclass(frozen=True)
class LocalProjectionVectors:
    """Server-only composition. The resolver must return the current approval for this purpose."""

    current: Callable[[UUID], DuplicateProjection | None]
    encoder: E5Embedder

    def vector(self, grievance_id: str, version: int) -> tuple[float, ...] | None:
        if not isinstance(self.encoder, E5Embedder) or not self.encoder.verified_local:
            raise AdapterUnavailable()
        raw = self.current(UUID(grievance_id))
        if raw is None:
            return None
        projection = DuplicateProjection.model_validate(raw.model_dump())
        if (str(projection.grievance_id), projection.grievance_version, projection.status) != (
            grievance_id,
            version,
            "approved",
        ):
            return None
        (vector,) = self.encoder.embed_passages((projection.sanitized_text,))
        return vector


class AdapterUnavailable(Exception):
    pass


def approved_unit(adapter, row):
    try:
        vector = adapter.vector(row.id, row.version)
        if vector is None:
            return None
        if (
            type(vector) is not tuple
            or not 1 <= len(vector) <= 2048
            or any(type(x) not in (float, int) or not math.isfinite(x) for x in vector)
        ):
            raise ValueError()
        norm = math.hypot(*vector)
        if not math.isfinite(norm) or norm == 0:
            raise ValueError()
        return tuple(x / norm for x in vector)
    except Exception:
        raise AdapterUnavailable() from None


def utc(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def agreement(first, second):
    if not first or not second or not first.strip() or not second.strip():
        return None
    return float(first.strip().casefold() == second.strip().casefold())


def compare(a, b, first, second, policy):
    if first is None or second is None or a.created_at is None or b.created_at is None:
        return None
    if len(first) != len(second):
        raise AdapterUnavailable()
    semantic = min(1.0, max(0.0, math.fsum(x * y for x, y in zip(first, second, strict=True))))
    age = abs((utc(a.created_at) - utc(b.created_at)).total_seconds()) / (
        86400 * policy.window_days
    )
    locality = agreement(a.locality, b.locality)
    taluka = agreement(a.taluka, b.taluka)
    if (
        a.category_id != b.category_id
        or age > 1
        or semantic < policy.semantic_floor
        or 1.0 not in (taluka, locality)
        or taluka == 0
    ):
        return None
    temporal = 1 - age
    score = (
        semantic * policy.semantic
        + policy.category
        + (locality or 0) * policy.locality
        + (taluka or 0) * policy.taluka
        + temporal * policy.temporal
    )
    if score < policy.threshold:
        return None
    reasons = ["similar_issue", "same_category", "within_window"]
    if locality:
        reasons.append("same_locality")
    if taluka:
        reasons.append("same_taluka")
    return Similarity(
        policy=policy,
        semantic=semantic,
        category=1,
        temporal=temporal,
        locality=locality,
        taluka=taluka,
        score=min(1.0, score),
        reasons=tuple(reasons),
    )
