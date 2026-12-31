"""Conversational agent intake for citizen drafts."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.orm import Session

from app.api.v1.auth import auth_settings, current_user
from app.core.config import Settings
from app.core.errors import DomainError
from app.db.session import get_db
from app.models import User
from app.schemas.agent_intake import AgentEligibility, AgentTurnRequest, AgentTurnResponse
from app.services.agent_intake import agent_turn, eligibility

router = APIRouter(prefix="/grievance-drafts", tags=["agent intake"])


@router.get("/{draft_id}/agent/eligibility", response_model=AgentEligibility)
def agent_eligibility(
    draft_id: UUID,
    version: Annotated[int, Query(ge=1)],
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
    request: Request,
):
    provider = getattr(request.app.state, "intake_provider", None)
    return eligibility(
        session,
        user.id,
        str(draft_id),
        version,
        provider=provider,
    )


@router.post("/{draft_id}/agent/turn", response_model=AgentTurnResponse)
def run_agent_turn(
    draft_id: UUID,
    payload: AgentTurnRequest,
    request: Request,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
    config: Annotated[Settings, Depends(auth_settings)],
    consent: Annotated[str | None, Header(alias="X-Agent-Intake-Consent")] = None,
):
    if consent != "explicit":
        raise DomainError("consent_required", "Agent intake consent required", 403)
    provider = getattr(request.app.state, "intake_provider", None)
    with Session(bind=session.get_bind(), expire_on_commit=False) as owned:
        return agent_turn(
            owned,
            user.id,
            str(draft_id),
            payload,
            provider,
            settings=config,
            correlation_id=getattr(request.state, "correlation_id", None),
            catalog=getattr(request.app.state, "routing_service", False),
        )