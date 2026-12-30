"""Privacy-scoped advisory recurrence for the officer lab."""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.v1.casework import Actor, Sessions, private
from app.services.casework import transaction
from app.services.recurrence import recurrence_candidates

router = APIRouter(prefix="/casework", dependencies=[Depends(private)])


@router.get("/departments/{dep}/recurrence")
def recurrence(dep: UUID, actor: Actor, sessions: Sessions):
    with transaction(sessions) as db:
        return recurrence_candidates(db, actor.id, str(dep))
