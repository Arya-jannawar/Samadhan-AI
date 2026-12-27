"""Phase 6 isolated composition only. No scheduler, real delivery or production mount."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import sessionmaker

from app.api.v1.auth import current_user
from app.api.v1.rag import primary_sessions
from app.models import User
from app.schemas.sla import Alert, MockAction, Proposal, Summary, Verdict, View
from app.services.sla import SlaService


def private_response(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(tags=["SLA intelligence"], dependencies=[Depends(private_response)])


def sla_service(sessions: Annotated[sessionmaker, Depends(primary_sessions)]):
    return SlaService(sessions)


Staff = Annotated[User, Depends(current_user)]
Service = Annotated[SlaService, Depends(sla_service)]
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=10000)]


@router.get("/grievances/{gid}/sla", response_model=View)
def individual(gid: UUID, actor: Staff, service: Service):
    return service.view(actor.id, str(gid))


@router.post("/grievances/{gid}/sla/assessments", response_model=View)
def refresh(gid: UUID, request: Request, actor: Staff, service: Service):
    return service.refresh(actor.id, str(gid), request.state.correlation_id)


@router.get("/grievances/{gid}/sla/alerts", response_model=list[Alert])
def alerts(gid: UUID, actor: Staff, service: Service, limit: Limit = 20, offset: Offset = 0):
    return service.alerts(actor.id, str(gid), limit, offset)


@router.get("/departments/{dep}/sla", response_model=Summary)
def department(dep: UUID, actor: Staff, service: Service, limit: Limit = 20, offset: Offset = 0):
    return service.department(actor.id, str(dep), limit, offset)


@router.get("/duplicate-groups/{group_id}/sla", response_model=Summary)
def group(group_id: UUID, actor: Staff, service: Service):
    return service.group(actor.id, str(group_id))


@router.post("/grievances/{gid}/sla/escalations", response_model=Proposal)
def propose(gid: UUID, request: Request, actor: Staff, service: Service):
    return service.propose(actor.id, str(gid), request.state.correlation_id)


@router.get("/sla/escalations/{pid}", response_model=Proposal)
def inspect(pid: UUID, actor: Staff, service: Service):
    return service.inspect(actor.id, str(pid))


@router.post("/sla/escalations/{pid}/review", response_model=MockAction)
def review(pid: UUID, body: Verdict, request: Request, actor: Staff, service: Service):
    return service.review(actor.id, str(pid), body, request.state.correlation_id)
