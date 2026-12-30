"""Process authenticated Cloud API deliveries using the existing citizen permissions."""

import hashlib
import logging
import time
from dataclasses import dataclass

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

logger = logging.getLogger(__name__)

LINK_DURATION = 30 * 86400
MAX_ATTEMPTS = 5
HELP = (
    "Send your grievance in one text to save a draft. Review and submit in the portal. "
    "TRACK <reference> checks status. STOP unlinks this number."
)
GREETINGS = {
    "HI",
    "HELLO",
    "HEY",
    "START",
    "NAMASTE",
    "GOOD MORNING",
    "GOOD AFTERNOON",
    "GOOD EVENING",
}
COMMANDS = {"HELP", "MENU", "INFO", "CONFIRM", "SUBMIT", "CANCEL"}
STATUS_RANK = {
    "received": 0,
    "processing": 1,
    "processed": 2,
    "pending_delivery": 3,
    "retry_pending": 3,
    "accepted_by_provider": 4,
    "sent": 5,
    "delivered": 6,
    "read": 7,
    "failed": 8,
}


@dataclass(frozen=True)
class SendResult:
    accepted: bool
    retryable: bool
    message_id: str | None = None
    error: str | None = None


def mask_phone(phone: str) -> str:
    return f"****{phone[-4:]}" if len(phone) >= 4 else "****"


def reply_for(
    db: Session,
    cfg: WhatsAppSettings,
    phone: str,
    body: str,
    now: int,
    sent: int,
    *,
    is_text: bool = True,
) -> str:
    sender = cfg.digest("sender:" + phone)
    db.execute(delete(WhatsAppLink).where(WhatsAppLink.expires <= now))
    link = db.scalar(select(WhatsAppLink).where(WhatsAppLink.sender == sender).with_for_update())
    pieces = body.split(maxsplit=1) if is_text else []
    command = pieces[0].upper() if pieces else ""
    arg = pieces[1] if len(pieces) > 1 else ""
    settings_url = cfg.portal_url + "/citizen/settings"
    if is_text and command == "LINK":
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
    if not is_text:
        return "Only text messages are supported. " + HELP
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
    normalized = " ".join(body.upper().split())
    if normalized in GREETINGS:
        return "Welcome to Samadhan AI. " + HELP
    if normalized in COMMANDS or not 1 <= len(body) <= 10000:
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


def send_text(cfg: WhatsAppSettings, phone: str, body: str) -> SendResult:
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
        if response.is_success:
            try:
                payload = response.json()
            except ValueError:
                return SendResult(accepted=False, retryable=True, error="invalid_json")
            if not isinstance(payload, dict):
                return SendResult(accepted=False, retryable=True, error="invalid_payload")
            messages = payload.get("messages")
            if isinstance(messages, list) and messages:
                first = messages[0]
                if isinstance(first, dict) and isinstance(first.get("id"), str) and first["id"].strip():
                    return SendResult(
                        accepted=True, retryable=False, message_id=first["id"].strip()
                    )
            return SendResult(accepted=False, retryable=True, error="missing_message_id")
        if response.status_code in (401, 403):
            return SendResult(accepted=False, retryable=True, error="provider_auth_error")
        if response.status_code == 429 or response.status_code >= 500:
            return SendResult(
                accepted=False, retryable=True, error=f"http_{response.status_code}"
            )
        return SendResult(accepted=False, retryable=False, error=f"http_{response.status_code}")
    except httpx.HTTPError:
        return SendResult(accepted=False, retryable=True, error="network_error")


def deliver(
    db: Session,
    cfg: WhatsAppSettings,
    mid: str,
    phone: str,
    body: str,
    sent: int,
    *,
    is_text: bool = True,
) -> bool:
    now = int(time.time())
    if not now - 86400 < sent <= now + 300:
        return True
    key = hashlib.sha256(f"{cfg.phone_number_id}:{mid}".encode()).hexdigest()
    masked = mask_phone(phone)
    with db.begin():
        db.execute(delete(WhatsAppReceipt).where(WhatsAppReceipt.created < now - 2 * 86400))
        receipt = db.get(WhatsAppReceipt, key, with_for_update=True, populate_existing=True)
        if receipt:
            if (
                receipt.reply is None
                or receipt.provider_message_id is not None
                or receipt.status in ("accepted_by_provider", "sent", "delivered", "read", "failed")
            ):
                return True
            if receipt.lease_until > now:
                return False
        else:
            receipt = WhatsAppReceipt(
                message_key=key,
                created=now,
                lease_until=0,
                status="received",
                status_updated_at=now,
            )
            db.add(receipt)
            db.flush()
            receipt.status = "processing"
            try:
                with db.begin_nested():
                    receipt.reply = reply_for(db, cfg, phone, body, now, sent, is_text=is_text)
                receipt.status = "processed"
            except DomainError as exc:
                if exc.status_code not in (403, 404):
                    raise
                receipt.reply = "Sign in to the portal for assistance."
                receipt.status = "processed"
            except IntegrityError:
                if not (is_text and body.upper().startswith("LINK ")):
                    raise
                receipt.reply = "Cannot link this number."
                receipt.status = "processed"
            receipt.status = "pending_delivery"
            receipt.status_updated_at = now
        reply = receipt.reply
        receipt.lease_until = now + 30
    # Never hold a database transaction open during a Graph API call.
    result = send_text(cfg, phone, reply)
    with db.begin():
        receipt = db.get(WhatsAppReceipt, key, with_for_update=True, populate_existing=True)
        receipt.lease_until = 0
        receipt.status_updated_at = now
        if result.accepted:
            receipt.provider_message_id = result.message_id
            receipt.status = "accepted_by_provider"
            receipt.last_error = None
            receipt.reply = None
            logger.info("whatsapp_reply_accepted recipient=%s", masked)
            return True
        receipt.attempts += 1
        receipt.last_error = result.error
        if result.retryable and receipt.attempts < MAX_ATTEMPTS:
            backoff = min(300, 2 ** min(receipt.attempts, 8))
            receipt.next_retry_at = now + backoff
            receipt.status = "retry_pending"
            logger.warning(
                "whatsapp_reply_retry_pending recipient=%s error=%s attempt=%d",
                masked,
                result.error,
                receipt.attempts,
            )
            return False
        receipt.status = "failed"
        receipt.reply = None
        logger.error(
            "whatsapp_reply_failed recipient=%s error=%s attempts=%d",
            masked,
            result.error,
            receipt.attempts,
        )
        return True


def record_status(
    db: Session,
    wamid: str,
    status: str,
    stamp: int,
    error_detail: str | None = None,
) -> None:
    if status not in ("sent", "delivered", "read", "failed"):
        return
    with db.begin():
        receipt = db.scalar(
            select(WhatsAppReceipt)
            .where(WhatsAppReceipt.provider_message_id == wamid)
            .with_for_update()
        )
        if not receipt:
            return
        if STATUS_RANK[status] <= STATUS_RANK.get(receipt.status, -1):
            return
        receipt.status = status
        receipt.status_updated_at = stamp
        if status == "failed" and error_detail:
            receipt.last_error = error_detail[:256]
