"""Process authenticated Cloud API deliveries using the existing citizen permissions."""

import hashlib
import time

import httpx
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.core.whatsapp import WhatsAppSettings
from app.models import Grievance
from app.models.whatsapp import WhatsAppLink, WhatsAppReceipt
from app.schemas.grievance_draft import DraftCreate
from app.services.grievance_draft import create_draft, require_read

LINK_DURATION = 30 * 86400
HELP = "Send your grievance in one text to save a draft. Review and submit in the portal. TRACK <reference> checks status. STOP unlinks this number."


def reply_for(
    db: Session, cfg: WhatsAppSettings, phone: str, body: str, now: int, sent: int
) -> str:
    sender = cfg.digest("sender:" + phone)
    db.execute(delete(WhatsAppLink).where(WhatsAppLink.expires <= now))
    link = db.scalar(select(WhatsAppLink).where(WhatsAppLink.sender == sender).with_for_update())
    pieces = body.split(maxsplit=1)
    command = pieces[0].upper() if pieces else ""
    arg = pieces[1] if len(pieces) > 1 else ""
    settings_url = cfg.portal_url + "/citizen/settings"
    if command == "LINK":
        challenge = cfg.digest(f"link:{phone}:{arg}")
        pending = db.scalar(
            select(WhatsAppLink).where(WhatsAppLink.challenge == challenge).with_for_update()
        )
        if link or not pending:
            return "Cannot link. Check your number and request a new code in Settings."
        require_read(db, pending.owner_id, pending.owner_id)
        pending.sender = sender
        pending.challenge = None
        pending.expires = now + LINK_DURATION
        return "WhatsApp linked. " + HELP
    if not link or sent < link.expires - LINK_DURATION:
        return "Link your WhatsApp number in Samadhan AI Settings first. " + settings_url
    if body.upper() == "STOP":
        db.delete(link)
        return "WhatsApp unlinked."
    owner = link.owner_id
    require_read(db, owner, owner)
    if command == "TRACK":
        case = db.scalar(
            select(Grievance).where(
                Grievance.owner_id == owner,
                Grievance.reference == arg.upper(),
                Grievance.sensitive_snapshot.is_(False),
                Grievance.identity_hiding_snapshot.is_(False),
            )
        )
        if case:
            return "Status: " + case.status.replace("_", " ")
        return "Sign in to check your grievance. " + cfg.portal_url + "/track"
    if (
        body.upper() in {"HELP", "HI", "HELLO", "START", "CONFIRM", "SUBMIT", "CANCEL"}
        or not 1 <= len(body) <= 10000
    ):
        return HELP
    # The protected draft service owns its session transaction. Its savepoint joins
    # the receipt transaction so a crash cannot leave an unrecorded draft.
    with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as owned:
        draft = create_draft(owned, owner, DraftCreate(complaint_text=body, language=link.language))
    prompt = {
        "en": "Draft saved. Sign in to review and submit.",
        "hi": "मसौदा सहेजा गया। जाँचने और जमा करने के लिए साइन इन करें।",
        "mr": "मसुदा जतन केला. तपासून सादर करण्यासाठी साइन इन करा.",
    }[link.language]
    return f"{prompt} {cfg.portal_url}/draft/{draft.id}"


def send_text(cfg: WhatsAppSettings, phone: str, body: str) -> bool:
    try:
        response = httpx.post(
            f"https://graph.facebook.com/{cfg.api_version}/{cfg.phone_number_id}/messages",
            headers={"Authorization": "Bearer " + cfg.access_token.get_secret_value()},
            json={
                "messaging_product": "whatsapp",
                "type": "text",
                "to": phone,
                "text": {"body": body, "preview_url": False},
            },
            timeout=5,
            follow_redirects=False,
        )
        if not response.is_success:
            return False
        payload = response.json()
        if not isinstance(payload, dict):
            return False
        messages = payload.get("messages")
        if not isinstance(messages, list) or not messages:
            return False
        first = messages[0]
        return isinstance(first, dict) and isinstance(first.get("id"), str) and bool(first["id"].strip())
    except (httpx.HTTPError, ValueError):
        return False


def deliver(db: Session, cfg: WhatsAppSettings, mid: str, phone: str, body: str, sent: int) -> bool:
    now = int(time.time())
    if not now - 86400 < sent <= now + 300:
        return True
    key = hashlib.sha256(f"{cfg.phone_number_id}:{mid}".encode()).hexdigest()
    with db.begin():
        db.execute(delete(WhatsAppReceipt).where(WhatsAppReceipt.created < now - 2 * 86400))
        receipt = db.get(WhatsAppReceipt, key, with_for_update=True, populate_existing=True)
        if receipt:
            if receipt.reply is None:
                return True
            if receipt.lease_until > now:
                return False
        else:
            receipt = WhatsAppReceipt(message_key=key, created=now, lease_until=0)
            db.add(receipt)
            db.flush()
            try:
                with db.begin_nested():
                    receipt.reply = reply_for(db, cfg, phone, body, now, sent)
            except DomainError as exc:
                if exc.status_code not in (403, 404):
                    raise
                receipt.reply = "Sign in to the portal for assistance."
            except IntegrityError:
                if not body.upper().startswith("LINK "):
                    raise
                receipt.reply = "Cannot link this number."
        reply = receipt.reply
        receipt.lease_until = now + 30
    # Never hold a database transaction open during a Graph API call.
    success = send_text(cfg, phone, reply)
    with db.begin():
        receipt = db.get(WhatsAppReceipt, key, with_for_update=True, populate_existing=True)
        receipt.lease_until = 0
        if success:
            receipt.reply = None
    return success
