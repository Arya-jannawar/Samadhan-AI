"""Citizen-owned grievance tracking; references do not grant access."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.db.session import get_db
from app.models import Grievance, User
from app.schemas.grievance_registration import GrievanceView, StatusView
from app.services.grievance_draft import inaccessible
from app.services.grievance_registration import list_owned, owned, status_history

router = APIRouter(prefix="/grievances", tags=["citizen grievances"])


@router.get("", response_model=list[GrievanceView])
def listing(
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    return list_owned(session, user.id, limit, offset)


@router.get("/by-reference/{reference}", response_model=GrievanceView)
def by_reference(
    reference: str,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
):
    identifier = session.scalar(
        select(Grievance.id).where(Grievance.reference == reference, Grievance.owner_id == user.id)
    )
    if identifier is None:
        raise inaccessible()
    return GrievanceView.model_validate(owned(session, user.id, identifier))


@router.get("/{grievance_id}", response_model=GrievanceView)
def get(
    grievance_id: UUID,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
):
    return GrievanceView.model_validate(owned(session, user.id, str(grievance_id)))


@router.get("/{grievance_id}/history", response_model=list[StatusView])
def history(
    grievance_id: UUID,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    return status_history(session, user.id, str(grievance_id), limit, offset)
