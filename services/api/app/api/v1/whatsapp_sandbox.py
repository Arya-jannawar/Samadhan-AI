"""Authenticated, local-only simulation of inbound WhatsApp text messages."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import UUID4, BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.db.session import get_db
from app.models import User
from app.schemas.grievance_draft import DraftCreate
from app.services.grievance_draft import create_draft

router = APIRouter(prefix="/whatsapp-sandbox", tags=["local WhatsApp sandbox"])


class Message(DraftCreate):
    # JSON carries UUIDs as strings. Keep the existing strict validation for draft fields.
    message_id: Annotated[UUID4, Field(strict=False)]


class DraftReceipt(BaseModel):
    draft_id: UUID


@router.post("/messages", response_model=DraftReceipt)
def receive(
    message: Message,
    response: Response,
    actor: Annotated[User, Depends(current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> DraftReceipt:
    response.headers["Cache-Control"] = "no-store"
    payload = DraftCreate.model_validate(message.model_dump(exclude={"message_id"}))
    with Session(bind=session.get_bind()) as owned:
        draft = create_draft(owned, actor.id, payload, sandbox_message_id=message.message_id)
    return DraftReceipt(draft_id=UUID(draft.id))
