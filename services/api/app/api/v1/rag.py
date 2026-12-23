"""Department-scoped recommendation route. Mounting requires coordinated integration."""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.core.errors import DomainError
from app.db.session import get_db
from app.models import User
from app.rag.contracts import RecommendationResult
from app.rag.integrated import IntegratedRecommendations
from app.rag.recommendations import ResolutionVerification, recommend
from app.rag.release import append_receipt
from app.rag.retrieval import RetrievalBackend
from app.rag.safety import staff_scope
from app.schemas.rag import RecommendationRequest
from app.services.audit import AuditInput, append_audit

router = APIRouter(prefix="/grievances", tags=["historical recommendations"])


@dataclass(frozen=True)
class RecommendationServices:
    retrieval: RetrievalBackend | IntegratedRecommendations
    verify_resolution: ResolutionVerification | None = None


def recommendation_services() -> RecommendationServices | None:
    """Disabled until an owner-approved local backend is wired."""
    return None


@router.post("/{grievance_id}/recommendations", response_model=RecommendationResult)
def grievance_recommendations(
    grievance_id: UUID,
    payload: RecommendationRequest,
    response: Response,
    actor: Annotated[User, Depends(current_user)],
    auth_session: Annotated[Session, Depends(get_db)],
    services: Annotated[RecommendationServices | None, Depends(recommendation_services)],
) -> RecommendationResult:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    denial = None
    actor_id = actor.id
    # Authentication may already own a read transaction. Commit the audit in a fresh session.
    with Session(bind=auth_session.get_bind()) as db, db.begin():
        try:
            scope = staff_scope(db, actor_id, grievance_id)
            if services is None or isinstance(services.retrieval, IntegratedRecommendations):
                # The official backend has no authoritative release transaction yet.
                result = RecommendationResult(status="unavailable", error="not_ready")
                reason = "domain_not_ready"
            else:
                retrieval = services.retrieval.retrieve(db, actor_id, grievance_id, payload.top_k)
                result = recommend(db, retrieval, services.verify_resolution)
                if result.status == "advisory":
                    reason = "verified_resolution_evidence"
                elif result.status == "insufficient_evidence":
                    reason = (
                        "resolution_unverified" if retrieval.evidence else "no_eligible_history"
                    )
                else:
                    reason = {
                        "not_ready": "domain_not_ready",
                        "incompatible_index": "generation_incompatible",
                    }.get(result.error, "adapter_unavailable")
            if staff_scope(db, actor_id, grievance_id) != scope:
                raise DomainError("resource_unavailable", "Resource unavailable", 404)
        except DomainError as exc:
            denial = exc
        allowed = denial is None
        append_audit(
            db,
            AuditInput(
                actor_type="HUMAN",
                actor_id=actor_id,
                action="authorization.check",
                target_type="grievance",
                target_id=str(grievance_id) if allowed else "unresolved",
                outcome="allowed" if allowed else "denied",
                reason_code="permission_granted" if allowed else "permission_denied",
            ),
        )
        recommendation_audit = AuditInput(
            actor_type="HUMAN",
            actor_id=actor_id,
            action="rag.recommendation",
            target_type="grievance",
            target_id=str(grievance_id) if allowed else "unresolved",
            outcome=result.status if allowed else "denied",
            reason_code=reason if allowed else "resource_unavailable",
        )
        # Legacy advisory output is reachable only through fictional test injection.
        # Its evidence has no release attestation revisions; never invent a receipt.
        if recommendation_audit.outcome != "advisory":
            append_receipt(db, decision_id=uuid4(), audit=recommendation_audit)
        else:
            append_audit(db, recommendation_audit)
    if denial is not None:
        raise denial
    if result.status == "unavailable":
        response.status_code = 503
    return result
