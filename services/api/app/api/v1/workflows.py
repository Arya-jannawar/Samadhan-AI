"""Unregistered workflow API. The isolated app must explicitly supply one ephemeral runtime."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from app.api.v1.auth import current_user
from app.core.errors import DomainError
from app.models import User
from app.workflow.contracts import Event, PublicStatus, Resume, Start


def runtime():
    raise DomainError("workflow_unavailable", "Workflow unavailable", 503)


def private(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/workflows", tags=["isolated workflows"], dependencies=[Depends(private)]
)
Actor = Annotated[User, Depends(current_user)]
Engine = Annotated[object, Depends(runtime)]


@router.post("", response_model=PublicStatus, status_code=201)
def start(payload: Start, request: Request, actor: Actor, engine: Engine):
    return engine.start(actor.id, payload, request.state.correlation_id)


@router.get("/{key}", response_model=PublicStatus)
def status(key: UUID, actor: Actor, engine: Engine):
    return engine.status(actor.id, key)


@router.get("/{key}/events", response_model=list[Event])
def events(key: UUID, actor: Actor, engine: Engine):
    return engine.events(actor.id, key)


@router.post("/{key}/resume", response_model=PublicStatus)
def resume(key: UUID, payload: Resume, actor: Actor, engine: Engine):
    return engine.resume(actor.id, key, payload)
