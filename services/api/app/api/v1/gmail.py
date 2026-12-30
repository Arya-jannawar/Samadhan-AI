"""Staff-authorized Gmail OAuth 2.0 connection and intake polling endpoints."""

import secrets
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.core.email import normalize_email
from app.core.gmail import GmailSettings
from app.db.session import get_db
from app.models import User, UserRole
from app.models.gmail import GmailConnection
from app.models.whatsapp import CommunicationPreference, WhatsAppNotification
from app.schemas.grievance_draft import Language
from app.services.gmail import (
    disconnect_mailbox,
    exchange_code,
    oauth_authorize_url,
    poll_mailbox,
)
from app.services.grievance_draft import inaccessible, require_read

Db = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(current_user)]


def _require_staff(db: Session, actor_id: str) -> None:
    has_staff = db.scalar(
        select(UserRole.id).where(UserRole.user_id == actor_id, UserRole.scope_type != "global").limit(1)
    )
    if has_staff is None:
        raise inaccessible()


def gmail_router(cfg: GmailSettings) -> APIRouter:
    router = APIRouter(prefix="/gmail", tags=["Gmail"])

    @router.get("/status")
    def status(actor: Actor, db: Db):
        _require_staff(db, actor.id)
        conn = db.get(GmailConnection, normalize_email(cfg.mailbox))
        return {
            "mailbox": normalize_email(cfg.mailbox),
            "status": conn.status if conn else "disconnected",
            "history_id": conn.history_id if conn else None,
            "updated_at": conn.updated_at if conn else 0,
        }

    @router.get("/oauth/start")
    def oauth_start(actor: Actor, db: Db):
        _require_staff(db, actor.id)
        state = secrets.token_urlsafe(24)
        return {"authorization_url": oauth_authorize_url(cfg, state), "state": state}

    @router.get("/oauth/callback")
    def oauth_callback(
        code: Annotated[str, Query(min_length=1, max_length=512)],
        actor: Actor,
        db: Db,
    ):
        _require_staff(db, actor.id)
        conn = exchange_code(db, cfg, code)
        return {"mailbox": conn.mailbox, "status": conn.status}

    @router.delete("/connection")
    def disconnect(actor: Actor, db: Db):
        _require_staff(db, actor.id)
        disconnect_mailbox(db, cfg.mailbox)
        return {"status": "disconnected"}

    @router.post("/poll")
    def poll(actor: Actor, db: Db):
        _require_staff(db, actor.id)
        return poll_mailbox(db, cfg)

    class CommPrefUpdate(BaseModel):
        model_config = ConfigDict(extra="forbid")
        email_opted_in: bool | None = None
        whatsapp_opted_in: bool | None = None
        preferred_channel: Literal["both", "whatsapp", "email"] | None = None
        preferred_language: Language | None = None

    @router.get("/preferences")
    def get_comm_preferences(actor: Actor, db: Db):
        pref = db.get(CommunicationPreference, actor.id)
        return {
            "email_opted_in": pref.email_opted_in if pref else True,
            "whatsapp_opted_in": pref.whatsapp_opted_in if pref else True,
            "preferred_channel": pref.preferred_channel if pref else "both",
            "preferred_language": pref.preferred_language if pref else "en",
        }

    @router.put("/preferences")
    def update_comm_preferences(payload: CommPrefUpdate, actor: Actor, db: Db):
        pref = db.get(CommunicationPreference, actor.id, with_for_update=True)
        if pref is None:
            pref = CommunicationPreference(user_id=actor.id, updated_at=int(time.time()))
            db.add(pref)
        if payload.email_opted_in is not None:
            pref.email_opted_in = payload.email_opted_in
        if payload.whatsapp_opted_in is not None:
            pref.whatsapp_opted_in = payload.whatsapp_opted_in
        if payload.preferred_channel is not None:
            pref.preferred_channel = payload.preferred_channel
        if payload.preferred_language is not None:
            pref.preferred_language = payload.preferred_language
        pref.updated_at = int(time.time())
        db.commit()
        return {
            "email_opted_in": pref.email_opted_in,
            "whatsapp_opted_in": pref.whatsapp_opted_in,
            "preferred_channel": pref.preferred_channel,
            "preferred_language": pref.preferred_language,
        }

    @router.get("/notifications")
    def email_notifications(actor: Actor, db: Db):
        require_read(db, actor.id, actor.id)
        rows = db.scalars(
            select(WhatsAppNotification)
            .where(
                WhatsAppNotification.recipient_id == actor.id,
                WhatsAppNotification.channel == "email",
            )
            .order_by(WhatsAppNotification.created_at.desc())
            .limit(50)
        )
        return [
            {
                "id": r.id,
                "grievance_id": r.grievance_id,
                "notification_type": r.notification_type,
                "subject": r.subject,
                "thread_id": r.thread_id,
                "status": r.status,
                "created_at": r.created_at,
            }
            for r in rows
        ]

    return router
