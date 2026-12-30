"""Meta webhook and authenticated citizen pairing endpoints."""

import hmac
import json
import re
import secrets
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.core.whatsapp import PHONE, WhatsAppSettings
from app.db.session import get_db
from app.models import User
from app.models.whatsapp import WhatsAppLink
from app.schemas.grievance_draft import Language
from app.services.grievance_draft import require_read
from app.services.whatsapp import deliver, record_status

Db = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(current_user)]


class Pair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str = Field(pattern=rf"^\+?{PHONE}$")
    language: Language


def objects(items):
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                yield item


def messages(payload: dict, cfg: WhatsAppSettings):
    if payload.get("object") != "whatsapp_business_account":
        return
    for entry in objects(payload.get("entry")):
        if entry.get("id") != cfg.business_account_id:
            continue
        for change in objects(entry.get("changes")):
            value = change.get("value")
            if change.get("field") != "messages" or not isinstance(value, dict):
                continue
            metadata = value.get("metadata")
            if (
                not isinstance(metadata, dict)
                or metadata.get("phone_number_id") != cfg.phone_number_id
            ):
                continue
            for msg in objects(value.get("messages")):
                mid, phone, stamp, text = (msg.get(k) for k in ("id", "from", "timestamp", "text"))
                if (
                    isinstance(mid, str)
                    and 0 < len(mid) <= 512
                    and isinstance(phone, str)
                    and re.fullmatch(PHONE, phone)
                    and isinstance(stamp, str)
                    and re.fullmatch(r"[0-9]{1,12}", stamp)
                ):
                    if (
                        msg.get("type") == "text"
                        and isinstance(text, dict)
                        and isinstance(text.get("body"), str)
                    ):
                        yield mid, phone, text["body"].strip(), int(stamp), True, None
                    elif (
                        msg.get("type") == "audio"
                        and isinstance(msg.get("audio"), dict)
                        and isinstance(msg["audio"].get("id"), str)
                    ):
                        yield mid, phone, "", int(stamp), False, msg["audio"]["id"].strip()
                    else:
                        yield mid, phone, "", int(stamp), False, None


def statuses(payload: dict, cfg: WhatsAppSettings):
    if payload.get("object") != "whatsapp_business_account":
        return
    for entry in objects(payload.get("entry")):
        if entry.get("id") != cfg.business_account_id:
            continue
        for change in objects(entry.get("changes")):
            value = change.get("value")
            if change.get("field") != "messages" or not isinstance(value, dict):
                continue
            metadata = value.get("metadata")
            if (
                not isinstance(metadata, dict)
                or metadata.get("phone_number_id") != cfg.phone_number_id
            ):
                continue
            for item in objects(value.get("statuses")):
                wamid = item.get("id")
                status = item.get("status")
                stamp = item.get("timestamp")
                if (
                    isinstance(wamid, str)
                    and 0 < len(wamid) <= 128
                    and isinstance(status, str)
                    and isinstance(stamp, str)
                    and re.fullmatch(r"[0-9]{1,12}", stamp)
                ):
                    error_detail = None
                    errors = item.get("errors")
                    if isinstance(errors, list) and errors and isinstance(errors[0], dict):
                        code = errors[0].get("code")
                        title = errors[0].get("title")
                        error_detail = f"meta_{code}" if code is not None else str(title or "")
                    yield wamid, status, int(stamp), error_detail


def cloud_router(cfg: WhatsAppSettings) -> APIRouter:
    router = APIRouter(prefix="/whatsapp", tags=["WhatsApp"])

    @router.get("/link")
    def status(actor: Actor, db: Db):
        link = db.get(WhatsAppLink, actor.id)
        return {
            "linked": bool(link and link.sender and link.expires > time.time()),
            "business_number": cfg.business_number,
        }

    @router.post("/link")
    def pair(payload: Pair, actor: Actor, db: Db):
        require_read(db, actor.id, actor.id)
        now = int(time.time())
        link = db.get(WhatsAppLink, actor.id, with_for_update=True)
        if link and link.sender and link.expires > now:
            raise HTTPException(409)
        if not link:
            link = WhatsAppLink(owner_id=actor.id)
            db.add(link)
        code = secrets.token_hex(12)
        link.sender = None
        link.language = payload.language
        link.challenge = cfg.digest(f"link:{payload.phone.lstrip('+')}:{code}")
        link.expires = now + 600
        db.commit()
        return {"code": code}

    @router.delete("/link")
    def unlink(actor: Actor, db: Db):
        db.execute(delete(WhatsAppLink).where(WhatsAppLink.owner_id == actor.id))
        db.commit()
        return {"linked": False}

    @router.get("/webhook", response_class=PlainTextResponse)
    def verify(request: Request):
        q = request.query_params
        if (
            q.get("hub.mode") != "subscribe"
            or not q.get("hub.challenge")
            or not hmac.compare_digest(
                q.get("hub.verify_token", "").encode(), cfg.verify_token.get_secret_value().encode()
            )
        ):
            raise HTTPException(403)
        return q["hub.challenge"]

    async def verified_payload(request: Request):
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 1024 * 1024:
                raise HTTPException(413)
            raw.extend(chunk)
        expected = hmac.new(cfg.app_secret.get_secret_value().encode(), raw, "sha256").hexdigest()
        signature = request.headers.get("x-hub-signature-256", "").encode()
        if not hmac.compare_digest(signature, ("sha256=" + expected).encode()):
            raise HTTPException(403)
        try:
            payload = json.loads(raw)
        except (ValueError, RecursionError) as exc:
            raise HTTPException(400) from exc
        if not isinstance(payload, dict):
            raise HTTPException(400)
        return payload

    @router.post("/webhook")
    def receive(db: Db, payload: Annotated[dict, Depends(verified_payload)]):
        retry = False
        for mid, phone, body, stamp, is_text, media_id in messages(payload, cfg):
            if not deliver(db, cfg, mid, phone, body, stamp, is_text=is_text, media_id=media_id):
                retry = True
        for wamid, status, stamp, error_detail in statuses(payload, cfg):
            record_status(db, wamid, status, stamp, error_detail)
        if retry:
            raise HTTPException(503)
        return {"ok": True}

    return router
