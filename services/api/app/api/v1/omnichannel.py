"""Unified omnichannel citizen memory view, draft switching, and officer timeline endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.db.session import get_db
from app.models import GrievanceDraft, User
from app.services.grievance_draft import EDITABLE, inaccessible, require_read
from app.services.omnichannel import (
    build_citizen_omnichannel_view,
    build_officer_timeline,
    sync_memory_turn,
)

Db = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(current_user)]

router = APIRouter(prefix="/omnichannel", tags=["Omnichannel"])


@router.get("/me")
def my_omnichannel(actor: Actor, db: Db):
    return build_citizen_omnichannel_view(db, actor.id)


@router.post("/drafts/{draft_id}/select")
def select_draft(draft_id: str, actor: Actor, db: Db):
    draft = db.get(GrievanceDraft, draft_id)
    if draft is None or draft.owner_id != actor.id or draft.state not in EDITABLE:
        raise inaccessible()
    require_read(db, actor.id, draft.owner_id)
    mem = sync_memory_turn(
        db,
        actor.id,
        channel="web",
        intent="draft_resumed",
        language=draft.language,
        draft_id=draft.id,
        draft_version=draft.version,
        pending_confirmation=False,
    )
    db.commit()
    return {
        "active_draft_id": mem.active_draft_id,
        "expected_draft_version": mem.expected_draft_version,
    }


@router.get("/grievances/{grievance_id}/timeline")
def grievance_timeline(grievance_id: str, actor: Actor, db: Db):
    return build_officer_timeline(db, actor.id, grievance_id)
