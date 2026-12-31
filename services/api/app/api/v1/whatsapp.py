"""Meta webhook and authenticated citizen pairing endpoints."""

import hmac
import json
import re
import secrets
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.v1.attachments import FORMATS
from app.api.v1.auth import current_user
from app.core.whatsapp import PHONE, WhatsAppSettings
from app.db.session import get_db
from app.models import Grievance, GrievanceDraft, User, UserRole
from app.models.whatsapp import WhatsAppEvidence, WhatsAppLink, WhatsAppNotification
from app.schemas.grievance_draft import Language
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.grievance_draft import inaccessible, require_read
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
                        yield mid, phone, text["body"].strip(), int(stamp), True, None, "text", None
                    elif (
                        msg.get("type") == "audio"
                        and isinstance(msg.get("audio"), dict)
                        and isinstance(msg["audio"].get("id"), str)
                    ):
                        yield mid, phone, "", int(stamp), False, msg["audio"]["id"].strip(), "audio", None
                    elif (
                        msg.get("type") == "image"
                        and isinstance(msg.get("image"), dict)
                        and isinstance(msg["image"].get("id"), str)
                    ):
                        img = msg["image"]
                        cap = img.get("caption") if isinstance(img.get("caption"), str) else ""
                        yield mid, phone, cap.strip(), int(stamp), False, img["id"].strip(), "image", None
                    elif msg.get("type") == "location" and isinstance(msg.get("location"), dict):
                        yield mid, phone, "", int(stamp), False, None, "location", msg["location"]
                    else:
                        yield mid, phone, "", int(stamp), False, None, "unsupported", None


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
        for mid, phone, body, stamp, is_text, media_id, kind, loc in messages(payload, cfg):
            if not deliver(
                db,
                cfg,
                mid,
                phone,
                body,
                stamp,
                is_text=is_text,
                media_id=media_id,
                kind=kind,
                location_payload=loc,
            ):
                retry = True
        for wamid, status, stamp, error_detail in statuses(payload, cfg):
            record_status(db, wamid, status, stamp, error_detail)
        if retry:
            raise HTTPException(503)
        return {"ok": True}

    def _serialize_evidence(row: WhatsAppEvidence) -> dict:
        return {
            "id": row.id,
            "evidence_type": row.evidence_type,
            "caption": row.caption,
            "ai_observation": row.ai_observation,
            "ai_category": row.ai_category,
            "ai_confidence": row.ai_confidence,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "location_name": row.location_name,
            "address": row.address,
            "sha256": row.sha256,
            "verification_status": row.verification_status,
            "created_at": row.created_at,
        }

    @router.get("/evidence/drafts/{draft_id}")
    def draft_evidence(draft_id: str, actor: Actor, db: Db):
        draft = db.get(GrievanceDraft, draft_id)
        if draft is None or draft.owner_id != actor.id:
            raise inaccessible()
        require_read(db, actor.id, draft.owner_id)
        rows = db.scalars(
            select(WhatsAppEvidence)
            .where(WhatsAppEvidence.draft_id == draft_id)
            .order_by(WhatsAppEvidence.created_at.asc())
        )
        return [_serialize_evidence(r) for r in rows]

    def _require_grievance_evidence_access(db: Session, actor_id: str, case: Grievance) -> None:
        if case.owner_id == actor_id:
            require_read(db, actor_id, case.owner_id)
            return
        if (
            case.department_id is not None
            and authorize(
                db, actor_id, "grievance.read_department", department_id=case.department_id
            ).allowed
        ):
            return
        raise inaccessible()

    @router.get("/evidence/grievances/{grievance_id}")
    def grievance_evidence(grievance_id: str, actor: Actor, db: Db):
        case = db.get(Grievance, grievance_id)
        if case is None:
            raise inaccessible()
        _require_grievance_evidence_access(db, actor.id, case)
        if not case.source_draft_id:
            return []
        rows = db.scalars(
            select(WhatsAppEvidence)
            .where(WhatsAppEvidence.draft_id == case.source_draft_id)
            .order_by(WhatsAppEvidence.created_at.asc())
        )
        return [_serialize_evidence(r) for r in rows]

    @router.get("/evidence/files/{evidence_id}")
    def download_evidence(evidence_id: str, actor: Actor, db: Db):
        row = db.get(WhatsAppEvidence, evidence_id)
        if row is None or row.content is None or row.media_type not in FORMATS:
            raise inaccessible()
        target_type, target_id = "grievance_draft", row.draft_id or row.id
        if row.owner_id == actor.id:
            require_read(db, actor.id, row.owner_id)
        else:
            case = (
                db.scalar(select(Grievance).where(Grievance.source_draft_id == row.draft_id))
                if row.draft_id
                else None
            )
            if case is None:
                raise inaccessible()
            _require_grievance_evidence_access(db, actor.id, case)
            target_type, target_id = "grievance", case.id
        append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor.id,
                "attachment.download",
                target_type,
                target_id,
                "allowed",
                "private_file_released",
            ),
        )
        db.commit()
        return Response(
            row.content,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{FORMATS[row.media_type][1]}"',
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    class PreferencesUpdate(BaseModel):
        model_config = ConfigDict(extra="forbid")
        opted_in: bool | None = None
        notifications_paused: bool | None = None
        language: Language | None = None

    @router.get("/preferences")
    def get_preferences(actor: Actor, db: Db):
        link = db.get(WhatsAppLink, actor.id)
        if not link:
            raise HTTPException(404)
        return {
            "opted_in": link.opted_in,
            "notifications_paused": link.notifications_paused,
            "language": link.language,
        }

    @router.put("/preferences")
    def update_preferences(payload: PreferencesUpdate, actor: Actor, db: Db):
        link = db.get(WhatsAppLink, actor.id, with_for_update=True)
        if not link:
            raise HTTPException(404)
        if payload.opted_in is not None:
            link.opted_in = payload.opted_in
        if payload.notifications_paused is not None:
            link.notifications_paused = payload.notifications_paused
        if payload.language is not None:
            link.language = payload.language
        db.commit()
        return {
            "opted_in": link.opted_in,
            "notifications_paused": link.notifications_paused,
            "language": link.language,
        }

    @router.get("/notifications")
    def my_notifications(actor: Actor, db: Db):
        require_read(db, actor.id, actor.id)
        rows = db.scalars(
            select(WhatsAppNotification)
            .where(WhatsAppNotification.recipient_id == actor.id)
            .order_by(WhatsAppNotification.created_at.desc())
            .limit(50)
        )
        return [
            {
                "id": r.id,
                "grievance_id": r.grievance_id,
                "notification_type": r.notification_type,
                "language": r.language,
                "status": r.status,
                "failure_category": r.failure_category,
                "created_at": r.created_at,
                "completed_at": r.completed_at,
            }
            for r in rows
        ]

    def _require_staff(db: Session, actor_id: str) -> None:
        has_staff = db.scalar(
            select(UserRole.id).where(UserRole.user_id == actor_id, UserRole.scope_type != "global").limit(1)
        )
        if has_staff is None:
            raise inaccessible()

    @router.get("/admin/notifications")
    def admin_notifications(actor: Actor, db: Db):
        _require_staff(db, actor.id)
        rows = db.scalars(
            select(WhatsAppNotification)
            .order_by(WhatsAppNotification.created_at.desc())
            .limit(100)
        )
        return [
            {
                "id": r.id,
                "grievance_id": r.grievance_id,
                "notification_type": r.notification_type,
                "channel": r.channel,
                "language": r.language,
                "status": r.status,
                "retry_count": r.retry_count,
                "failure_category": r.failure_category,
                "scheduled_at": r.scheduled_at,
                "created_at": r.created_at,
                "completed_at": r.completed_at,
            }
            for r in rows
        ]

    @router.post("/admin/notifications/{notification_id}/retry")
    def admin_retry_notification(notification_id: str, actor: Actor, db: Db):
        _require_staff(db, actor.id)
        row = db.get(WhatsAppNotification, notification_id, with_for_update=True)
        if row is None:
            raise inaccessible()
        if row.status not in ("failed", "blocked") or row.provider_message_id is not None:
            raise HTTPException(409)
        row.status = "pending"
        row.next_retry_at = 0
        row.failure_category = None
        db.commit()
        return {"id": row.id, "status": row.status}

    return router
