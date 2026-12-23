"""Local advisory recommendations based on verified historical evidence."""

from collections.abc import Callable
from uuid import UUID

from sqlalchemy.orm import Session

from app.rag.contracts import RecommendationResult, RetrievalResult, RetrievedEvidence

ResolutionVerification = Callable[[Session, RetrievedEvidence], bool]


def recommend(
    session: Session, retrieval: RetrievalResult, verify_resolution: ResolutionVerification | None
) -> RecommendationResult:
    if retrieval.status == "unavailable":
        return RecommendationResult(status="unavailable", error=retrieval.error)

    # No official resolution fields have been verified. An authoritative resolution
    # verifier can later attest to specific evidence without giving us free text.
    try:
        supporting = tuple(
            item.historical_id
            for item in retrieval.evidence
            if verify_resolution is not None and verify_resolution(session, item) is True
        )
    except Exception:
        return RecommendationResult(status="unavailable", error="adapter_unavailable")
    return verified_recommendation(supporting)


def verified_recommendation(supporting: tuple[UUID, ...]) -> RecommendationResult:
    """Build the public advisory shape from already verified, ordered evidence IDs."""
    if not supporting:
        return RecommendationResult(
            status="insufficient_evidence",
            limitations=("resolution_data_unavailable", "human_review_required"),
        )
    return RecommendationResult(
        status="advisory",
        supporting_ids=supporting,
        evidence_summary="validated_historical_records",
        suggestion="review_validated_precedents",
        limitations=("similarity_unverified", "human_review_required"),
    )
