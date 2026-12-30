"""Lab-only precedent retrieval from imported mock history (supporting evidence, not decisions)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import DomainError
from app.models import Category, Grievance, HistoricalGrievance
from app.rag.contracts import IndexSpec, RecommendationResult
from app.rag.embeddings import MODEL
from app.rag.finalization import Decision
from app.rag.safety import staff_scope
from app.services.audit import AuditInput, append_audit
from app.services.catalog_advisory import concept_scores


def demo_release_enabled() -> bool:
    return os.environ.get("SAMADHAN_RAG_DEMO_RELEASE") == "approved" and (
        os.environ.get("SAMADHAN_DEMO_MODE") == "unified"
        or os.environ.get("SAMADHAN_OFFICER_LAB")
    )


@dataclass(frozen=True)
class DemoHistoricalBackend:
    """Marker backend wired when demo release env flags are set."""

    spec: IndexSpec = IndexSpec(
        index_version="demo-lab-v1",
        model=MODEL,
        dataset="fictional_fixture",
        dataset_version="demo-history",
        policy_version="demo-policy",
    )

    @property
    def embedder(self):
        return self

    @property
    def verified_local(self) -> bool:
        return True


def _history_directory(session: Session, category_id: str) -> tuple[tuple[str, str], ...]:
    rows = session.execute(
        select(HistoricalGrievance, Category)
        .join(Category, Category.id == HistoricalGrievance.category_id)
        .where(HistoricalGrievance.category_id == category_id)
        .limit(501)
    ).all()
    directory = []
    for record, cat in rows:
        payload = record.source_payload or {}
        text = str(payload.get("complaint_text") or payload.get("description") or "")
        if len(text) < 8:
            continue
        if cat.is_sensitive or cat.is_identity_hiding:
            continue
        if str(payload.get("sensitive", "False")) != "False":
            continue
        directory.append((record.id, text[:2000]))
    return tuple(directory)


def search_precedents(
    session: Session, actor_id: str, grievance_id: UUID, top_k: int
) -> RecommendationResult:
    staff_scope(session, actor_id, grievance_id)
    grievance = session.get(Grievance, str(grievance_id))
    if grievance is None:
        return RecommendationResult(status="unavailable", error="resource_unavailable")
    directory = _history_directory(session, grievance.category_id)
    if not directory:
        return RecommendationResult(status="insufficient_evidence", human_review_required=True)
    scores = concept_scores(tuple((h, t) for h, t in directory), grievance.complaint_text[:4000])
    ranked = sorted(scores, reverse=True)
    if not ranked or ranked[0][0] < 0.12:
        return RecommendationResult(status="insufficient_evidence", human_review_required=True)
    limit = max(1, min(top_k, 5))
    picks = [UUID(hid) for score, hid in ranked[:limit] if score >= ranked[0][0] * 0.55]
    return RecommendationResult(
        status="advisory",
        supporting_ids=tuple(picks),
        human_review_required=True,
        suggestion="review_validated_precedents",
        evidence_summary="validated_historical_records",
    )


def finalize_demo(
    sessions: sessionmaker[Session],
    request: Decision,
    top_k: int,
    *,
    require_authorization_audit: bool,
) -> RecommendationResult:
    with sessions() as db:
        if require_authorization_audit:
            try:
                staff_scope(db, str(request.actor), request.grievance)
                allowed = True
            except Exception:
                allowed = False
            append_audit(
                db,
                AuditInput(
                    actor_type="HUMAN",
                    actor_id=str(request.actor),
                    action="authorization.check",
                    target_type="grievance",
                    target_id=str(request.grievance) if allowed else "unresolved",
                    outcome="allowed" if allowed else "denied",
                    reason_code="permission_granted" if allowed else "permission_denied",
                    correlation_id=str(request.correlation),
                ),
            )
            if not allowed:
                raise DomainError("resource_unavailable", "Resource unavailable", 404)
            db.commit()
        with sessions() as reader:
            result = search_precedents(reader, str(request.actor), request.grievance, top_k)
        with sessions.begin() as db:
            append_audit(
                db,
                AuditInput(
                    actor_type="SYSTEM",
                    actor_id=None,
                    action="rag.recommendation",
                    target_type="grievance",
                    target_id=str(request.grievance),
                    outcome="advisory" if result.status == "advisory" else result.status,
                    reason_code="verified_resolution_evidence"
                    if result.status == "advisory"
                    else "no_eligible_history",
                    correlation_id=str(request.correlation),
                    model_id="demo-historical-concept-v1",
                ),
            )
        return result