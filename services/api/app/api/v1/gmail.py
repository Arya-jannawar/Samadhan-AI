"""Staff-authorized Gmail OAuth 2.0 connection and intake polling endpoints."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.core.email import normalize_email
from app.core.gmail import GmailSettings
from app.db.session import get_db
from app.models import User, UserRole
from app.models.gmail import GmailConnection
from app.services.gmail import (
    disconnect_mailbox,
    exchange_code,
    oauth_authorize_url,
    poll_mailbox,
)
from app.services.grievance_draft import inaccessible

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

    return router
