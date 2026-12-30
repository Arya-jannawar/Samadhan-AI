"""Authenticated citizen draft endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.auth import auth_settings, current_user
from app.core.config import Settings
from app.core.errors import DomainError
from app.db.session import get_db
from app.models import GrievanceDraft, User
from app.schemas.clarification import ClarificationInput, QuestionView
from app.schemas.grievance_draft import (
    AnalysisView,
    DraftCreate,
    DraftEdit,
    DraftView,
    ExpectedVersion,
    StructuredIntakeEligibility,
    StructuredIntakeView,
)
from app.schemas.grievance_registration import ConfirmationInput, GrievanceView, PreviewView
from app.services.clarification import answer_question, questions_for
from app.services.grievance_draft import (
    analyze_draft,
    change_draft,
    create_draft,
    get_draft,
    inaccessible,
    list_drafts,
)
from app.services.grievance_registration import confirm, preview
from app.services.structured_intake import eligibility, structured_intake_draft

router = APIRouter(prefix="/grievance-drafts", tags=["grievance drafts"])


structured_router = APIRouter(prefix="/grievance-drafts", tags=["isolated structured intake"])


@router.post("", response_model=DraftView, status_code=201)
def create(
    payload: DraftCreate,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
):
    with Session(bind=session.get_bind(), expire_on_commit=False) as owned:
        return create_draft(owned, user.id, payload)


@router.get("", response_model=list[DraftView])
def listing(
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    return list_drafts(session, user.id, limit, offset)


@router.get("/{draft_id}", response_model=DraftView)
def get(
    draft_id: UUID,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
):
    return get_draft(session, user.id, str(draft_id))


@router.patch("/{draft_id}", response_model=DraftView)
def patch(
    draft_id: UUID,
    payload: DraftEdit,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
):
    with Session(bind=session.get_bind(), expire_on_commit=False) as owned:
        return change_draft(
            owned,
            user.id,
            str(draft_id),
            payload.expected_version,
            changes=payload.model_dump(exclude_unset=True, exclude={"expected_version"}),
        )


@router.post("/{draft_id}/abandon", response_model=DraftView)
def abandon(
    draft_id: UUID,
    payload: ExpectedVersion,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
):
    with Session(bind=session.get_bind(), expire_on_commit=False) as owned:
        return change_draft(owned, user.id, str(draft_id), payload.expected_version, abandon=True)


@router.post("/{draft_id}/analyze", response_model=AnalysisView)
def analyze(
    request: Request,
    draft_id: UUID,
    payload: ExpectedVersion,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
):
    with Session(bind=session.get_bind(), expire_on_commit=False) as owned:
        return analyze_draft(owned, user.id, str(draft_id), payload.expected_version,
                             catalog=getattr(request.app.state, "routing_service", False))


@structured_router.get("/{draft_id}/structured-intake/eligibility", response_model=StructuredIntakeEligibility)
def structured_intake_eligibility(
    draft_id: UUID,
    version: Annotated[int, Query(ge=1)],
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
    request: Request,
):
    provider = getattr(request.app.state, "intake_provider", None)
    provider_available = bool(provider and provider.available)
    return eligibility(
        session, user.id, str(draft_id), version, provider_available=provider_available
    )


@structured_router.post("/{draft_id}/structured-intake", response_model=StructuredIntakeView)
def structured_intake(
    draft_id: UUID,
    payload: ExpectedVersion,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
    request: Request,
    consent: Annotated[str | None, Header(alias="X-Structured-Intake-Consent")] = None,
):
    if consent != "explicit":
        raise DomainError("consent_required", "Structured intake consent required", 403)
    provider = getattr(request.app.state, "intake_provider", None)
    with Session(bind=session.get_bind(), expire_on_commit=False) as owned:
        return structured_intake_draft(
            owned,
            user.id,
            str(draft_id),
            payload.expected_version,
            provider,
            correlation_id=getattr(request.state, "correlation_id", None),
        )


@router.get("/{draft_id}/clarifications", response_model=list[QuestionView])
def clarifications(
    draft_id: UUID,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
):
    draft = session.get(GrievanceDraft, str(draft_id))
    if draft is None:
        raise inaccessible()
    return questions_for(session, user.id, draft)


@router.post("/{draft_id}/clarifications/{question_id}/answer", response_model=DraftView)
def answer(
    draft_id: UUID,
    question_id: str,
    payload: ClarificationInput,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
):
    with Session(bind=session.get_bind(), expire_on_commit=False) as owned:
        return answer_question(owned, user.id, str(draft_id), question_id, payload)


@router.get("/{draft_id}/preview", response_model=PreviewView)
def get_preview(
    request: Request,
    draft_id: UUID,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
    config: Annotated[Settings, Depends(auth_settings)],
):
    return preview(session, user.id, str(draft_id), config, catalog=getattr(request.app.state, "routing_service", False))


@router.post("/{draft_id}/confirm", response_model=GrievanceView)
def confirm_draft(
    request: Request,
    background_tasks: BackgroundTasks,
    draft_id: UUID,
    payload: ConfirmationInput,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
    config: Annotated[Settings, Depends(auth_settings)],
):
    with Session(bind=session.get_bind(), expire_on_commit=False) as owned:
        created = confirm(
            owned, user.id, str(draft_id), payload.expected_version, payload.preview_token, config,
            receipt_service=getattr(request.app.state, "receipt_service", False),
        )
    from app.services.agent_autopilot import agent_autopilot_enabled, start_autopilot_pipeline

    if (agent_autopilot_enabled() and created.status == "awaiting_human_review"
            and getattr(request.app.state, "routing_service", False)):
        background_tasks.add_task(
            start_autopilot_pipeline,
            str(created.id),
            getattr(request.state, "correlation_id", None),
            sessions=sessionmaker(session.get_bind(), expire_on_commit=False),
            expected_version=1,
        )
    return created
