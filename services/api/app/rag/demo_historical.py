"""Lab-only precedent retrieval from imported mock history (supporting evidence, not decisions)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import DomainError
from app.models import (
    Grievance,
    HistoricalApprovalRevision,
    HistoricalGrievance,
    ReleaseDomain,
    ResolutionAttestation,
)
from app.rag.contracts import IndexSpec, RecommendationResult
from app.rag.embeddings import MODEL
from app.rag.finalization import Decision
from app.rag.recommendations import verified_recommendation
from app.rag.reviewer import witnessed
from app.rag.safety import staff_scope
from app.services.audit import AuditInput, append_audit
from app.services.casework import transaction
from app.services.catalog_advisory import concept_scores


def demo_release_enabled() -> bool:
    return os.environ.get("SAMADHAN_RAG_DEMO_RELEASE") == "approved" and (
        os.environ.get("SAMADHAN_DEMO_MODE") == "unified" or os.environ.get("SAMADHAN_OFFICER_LAB")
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


def _history_directory(session: Session, category_id: str, department_id: str):
    doc = HistoricalApprovalRevision
    att = ResolutionAttestation
    rows = session.execute(
        select(HistoricalGrievance, doc, att, ReleaseDomain.dataset)
        .join(doc, doc.historical_id == HistoricalGrievance.id)
        .join(ReleaseDomain, ReleaseDomain.id == doc.domain_id)
        .join(att, att.document_revision == doc.id)
        .where(
            HistoricalGrievance.category_id == category_id,
            HistoricalGrievance.department_id == department_id,
            ReleaseDomain.status == "enabled",
            doc.active_slot == 1,
            doc.status == "approved",
            att.active_slot == 1,
            att.status == "approved",
            att.domain_id == doc.domain_id,
            att.digest == doc.digest,
            att.historical_id == doc.historical_id,
        )
        .order_by(HistoricalGrievance.id)
        .limit(501)
    )
    directory = []
    for record, document, attestation, dataset in rows:
        payload = record.source_payload or {}
        if (
            payload.get("data_origin") != "SYNTHETIC_DEMO"
            or payload.get("status") not in ("Resolved", "Closed")
            or payload.get("resolution_actor") != "HUMAN_OFFICER"
            or payload.get("ai_auto_closed") != "False"
            or not payload.get("resolution_date")
            or not isinstance(payload.get("resolution_text"), str)
            or not payload["resolution_text"].strip()
            or any(payload.get(key) != "False" for key in ("sensitive", "identity_hiding"))
        ):
            continue
        try:
            if not witnessed(session, dataset, record, document, attestation.id):
                continue
        except ValueError:
            continue
        text = payload.get("complaint_text")
        if isinstance(text, str) and len(text.strip()) >= 8:
            directory.append((record.id, text[:2000]))
    return tuple(directory)


def search_precedents(
    session: Session, actor_id: str, grievance_id: UUID, top_k: int
) -> RecommendationResult:
    staff_scope(session, actor_id, grievance_id)
    grievance = session.get(Grievance, str(grievance_id))
    if grievance is None:
        return RecommendationResult(status="unavailable", error="resource_unavailable")
    directory = _history_directory(session, grievance.category_id, grievance.department_id)
    if not directory:
        return verified_recommendation(())
    scores = concept_scores(tuple((h, t) for h, t in directory), grievance.complaint_text[:4000])
    ranked = sorted(scores, reverse=True)
    if not ranked or ranked[0][0] < 0.12:
        return verified_recommendation(())
    limit = max(1, min(top_k, 5))
    picks = [UUID(hid) for score, hid in ranked[:limit] if score >= max(0.12, ranked[0][0] * 0.55)]
    return verified_recommendation(tuple(picks))


def finalize_demo(
    sessions: sessionmaker[Session],
    request: Decision,
    top_k: int,
    *,
    require_authorization_audit: bool,
) -> RecommendationResult:
    # Check current staff scope and record the outcome in the same SQLite transaction.
    with transaction(sessions, write=True) as db:
        try:
            result = search_precedents(db, str(request.actor), request.grievance, top_k)
        except DomainError:
            result = None
        allowed = result is not None
        target = str(request.grievance) if allowed else "unresolved"
        if require_authorization_audit:
            append_audit(
                db,
                AuditInput(
                    "HUMAN",
                    str(request.actor),
                    "authorization.check",
                    "grievance",
                    target,
                    "allowed" if allowed else "denied",
                    "permission_granted" if allowed else "permission_denied",
                    str(request.correlation),
                ),
            )
        outcome = result.status if allowed else "denied"
        reason = {
            "advisory": "verified_resolution_evidence",
            "insufficient_evidence": "no_eligible_history",
            "denied": "resource_unavailable",
            "unavailable": "adapter_unavailable",
        }[outcome]
        append_audit(
            db,
            AuditInput(
                "HUMAN",
                str(request.actor),
                "rag.recommendation",
                "grievance",
                target,
                outcome,
                reason,
                str(request.correlation),
            ),
        )
    if result is None:
        raise DomainError("resource_unavailable", "Resource unavailable", 404)
    return result
