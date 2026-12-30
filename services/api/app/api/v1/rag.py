"""Internal recommendation endpoint. Only the isolated integration app mounts it."""

from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.auth import current_user
from app.db.session import get_db
from app.models import User
from app.rag.contracts import RecommendationResult
from app.rag.finalization import Decision, finalize
from app.rag.integrated import IntegratedRecommendations
from app.schemas.rag import RecommendationRequest

router = APIRouter(prefix="/grievances", tags=["historical recommendations"])


def recommendation_services() -> IntegratedRecommendations | Any | None:
    from app.rag.demo_historical import DemoHistoricalBackend, demo_release_enabled

    if demo_release_enabled():
        return DemoHistoricalBackend()
    return None


def primary_sessions(auth_session: Annotated[Session, Depends(get_db)]) -> sessionmaker:
    """Independent root transactions on the same trusted primary as authentication."""
    return sessionmaker(bind=auth_session.get_bind(), expire_on_commit=False)


@router.post("/{grievance_id}/recommendations", response_model=RecommendationResult)
def grievance_recommendations(
    grievance_id: UUID,
    payload: RecommendationRequest,
    request: Request,
    response: Response,
    actor: Annotated[User, Depends(current_user)],
    sessions: Annotated[sessionmaker, Depends(primary_sessions)],
    backend: Annotated[Any | None, Depends(recommendation_services)],
) -> RecommendationResult:
    decision = Decision(uuid4(), UUID(actor.id), grievance_id, UUID(request.state.correlation_id))
    result = finalize(sessions, backend, decision, payload.top_k, require_authorization_audit=True)
    if result.status == "unavailable":
        response.status_code = 503
    return result
