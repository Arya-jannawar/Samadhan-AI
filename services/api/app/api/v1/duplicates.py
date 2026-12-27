"""Isolated Phase 5 router. Production registration and main.py do not import this router."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import sessionmaker

from app.api.v1.auth import current_user
from app.api.v1.rag import primary_sessions
from app.models import User
from app.schemas.duplicates import (
    Detection,
    GroupReview,
    Ranking,
    Relationship,
    Review,
    ReviewedGroup,
    Withdrawal,
)
from app.services.duplicates import DuplicateService

router = APIRouter(tags=["duplicate review"])


def duplicate_service(sessions: Annotated[sessionmaker, Depends(primary_sessions)]):
    return DuplicateService(sessions)


Staff = Annotated[User, Depends(current_user)]
Service = Annotated[DuplicateService, Depends(duplicate_service)]


@router.post("/grievances/{grievance_id}/duplicate-candidates", response_model=Ranking)
def detect(
    grievance_id: UUID,
    body: Detection,
    request: Request,
    response: Response,
    actor: Staff,
    service: Service,
):
    result = service.detect(actor.id, str(grievance_id), body, request.state.correlation_id)
    response.headers["Cache-Control"] = "no-store"
    if result.status == "unavailable":
        response.status_code = 503
    return result


@router.get("/grievances/{grievance_id}/duplicate-candidates", response_model=Ranking)
def candidates(
    grievance_id: UUID,
    response: Response,
    actor: Staff,
    service: Service,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    response.headers["Cache-Control"] = "no-store"
    return service.candidates(actor.id, str(grievance_id), limit, offset)


@router.post("/duplicate-pairs/{pair_id}/review", response_model=Relationship)
def review(
    pair_id: UUID,
    body: Review,
    request: Request,
    response: Response,
    actor: Staff,
    service: Service,
):
    response.headers["Cache-Control"] = "no-store"
    return service.decide(
        actor.id,
        str(pair_id),
        body.version,
        body.decision,
        body.reason,
        request.state.correlation_id,
    )


@router.post("/duplicate-groups", response_model=ReviewedGroup)
def assemble(
    body: GroupReview, request: Request, response: Response, actor: Staff, service: Service
):
    response.headers["Cache-Control"] = "no-store"
    return service.assemble(actor.id, body, request.state.correlation_id)


@router.get("/duplicate-groups/{pair_id}", response_model=Relationship | ReviewedGroup)
def group(pair_id: UUID, response: Response, actor: Staff, service: Service):
    response.headers["Cache-Control"] = "no-store"
    return service.group(actor.id, str(pair_id))


@router.post("/duplicate-groups/{pair_id}/withdraw", response_model=Relationship | ReviewedGroup)
def withdraw(
    pair_id: UUID,
    body: Withdrawal,
    request: Request,
    response: Response,
    actor: Staff,
    service: Service,
):
    response.headers["Cache-Control"] = "no-store"
    return service.decide(
        actor.id, str(pair_id), body.version, "withdraw", body.reason, request.state.correlation_id
    )
