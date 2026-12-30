"""Process authenticated Cloud API deliveries using the existing citizen permissions."""

import hashlib
import logging
import time
from dataclasses import dataclass

import httpx
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import DomainError
from app.core.whatsapp import WhatsAppSettings
from app.models import Category, Grievance, GrievanceDraft
from app.models.whatsapp import WhatsAppConversation, WhatsAppLink, WhatsAppReceipt
from app.schemas.grievance_draft import DraftCreate
from app.services.classification import classify_local
from app.services.extraction import extract_local
from app.services.grievance_draft import change_draft, create_draft, require_read
from app.services.grievance_registration import confirm, preview
from app.services.whatsapp_nlu import analyze_message
from app.services.whatsapp_voice import process_voice_note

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


def _localized(style: str, en: str, hi: str, mr: str, hinglish: str | None = None, roman_mr: str | None = None) -> str:
    return {
        "en": en,
        "hi": hi,
        "mr": mr,
        "hinglish": hinglish or hi,
        "roman_marathi": roman_mr or mr,
    }.get(style, en)


def _missing_prompt(style: str, missing: list[str]) -> str:
    labels = {
        "en": {"locality": "locality/ward", "taluka": "taluka", "incident_date": "date (YYYY-MM-DD)"},
        "hi": {"locality": "मोहल्ला/वार्ड", "taluka": "तालुका", "incident_date": "तारीख (YYYY-MM-DD)"},
        "mr": {"locality": "परिसर/प्रभाग", "taluka": "तालुका", "incident_date": "तारीख (YYYY-MM-DD)"},
        "hinglish": {"locality": "locality/ward", "taluka": "taluka", "incident_date": "date (YYYY-MM-DD)"},
        "roman_marathi": {"locality": "parisar/ward", "taluka": "taluka", "incident_date": "tarikh (YYYY-MM-DD)"},
    }
    names = ", ".join(labels.get(style, labels["en"]).get(m, m) for m in missing)
    return _localized(
        style,
        f"Draft saved. Please share: {names}.",
        f"मसौदा सहेजा गया। कृपया बताएं: {names}।",
        f"मसुदा जतन केला. कृपया कळवा: {names}.",
        f"Draft save ho gaya. Kripya batayein: {names}.",
        f"Draft save zhala. Krupaya sanga: {names}.",
    )


def _get_or_create_conversation(
    db: Session, owner_id: str, default_lang: str, now: int
) -> WhatsAppConversation:
    conv = db.get(WhatsAppConversation, owner_id, with_for_update=True)
    if conv is None:
        conv = WhatsAppConversation(
            owner_id=owner_id,
            preferred_language=default_lang,
            reply_style=default_lang,
            current_intent="idle",
            supplied_fields={},
            missing_fields=[],
            pending_confirmation=False,
            updated_at=now,
        )
        db.add(conv)
        db.flush()
    return conv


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
    owner = link.owner_id
    if body.upper() == "STOP":
        db.execute(delete(WhatsAppConversation).where(WhatsAppConversation.owner_id == owner))
        db.delete(link)
        return "WhatsApp unlinked."
    require_read(db, owner, owner)
    conv = _get_or_create_conversation(db, owner, link.language, now)
    active_draft = None
    if conv.active_draft_id:
        row = db.get(GrievanceDraft, conv.active_draft_id)
        if row and row.owner_id == owner and row.state != "confirmed" and row.state != "abandoned":
            active_draft = row
        else:
            conv.active_draft_id = None
            conv.pending_confirmation = False

    nlu = analyze_message(
        body,
        current_lang=conv.preferred_language,
        current_style=conv.reply_style,
        has_active_draft=active_draft is not None,
        pending_confirmation=conv.pending_confirmation,
    )
    conv.preferred_language = nlu.language
    conv.reply_style = nlu.reply_style
    conv.current_intent = nlu.intent
    conv.updated_at = now
    link.language = nlu.language
    style = nlu.reply_style

    if nlu.language_switched:
        return _localized(
            style,
            "Language updated to English. " + HELP,
            "भाषा हिंदी में बदल दी गई है। " + HELP,
            "भाषा मराठीत बदलली आहे. " + HELP,
            "Language Hinglish mein set ho gayi hai. " + HELP,
            "Bhasha Roman Marathi madhe set keli ahe. " + HELP,
        )

    if nlu.intent == "spam_malicious":
        return _localized(
            style,
            "Request blocked. Only authorized citizen grievance commands are supported. " + HELP,
            "अनुरोध अस्वीकार किया गया। केवल अधिकृत नागरिक शिकायतें दर्ज की जा सकती हैं।",
            "विनंती नाकारली. फक्त अधिकृत नागरिक तक्रारी नोंदवता येतात.",
        )

    if nlu.intent == "greeting":
        return _localized(
            style,
            "Welcome to Samadhan AI. " + HELP,
            "समाधान AI में आपका स्वागत है। " + HELP,
            "समाधान AI मध्ये आपले स्वागत आहे. " + HELP,
            "Samadhan AI mein aapka swagat hai. " + HELP,
            "Samadhan AI madhe tumche swagat ahe. " + HELP,
        )

    if nlu.intent in ("help_request", "unrelated"):
        return HELP

    if nlu.intent == "general_info":
        return _localized(
            style,
            "Samadhan AI helps you save grievance drafts, clarify details, and track cases after portal confirmation. "
            + HELP,
            "समाधान AI आपकी शिकायत का मसौदा सहेजने और स्थिति जानने में मदद करता है। " + HELP,
            "समाधान AI तुमची तक्रार जतन करण्यात आणि स्थिती तपासण्यात मदत करते. " + HELP,
        )

    if nlu.intent == "resolution_dispute":
        return _localized(
            style,
            "To dispute or reopen a resolution, sign in to the portal: " + cfg.portal_url + "/track",
            "समाधान पर आपत्ति दर्ज करने के लिए पोर्टल पर साइन इन करें: " + cfg.portal_url + "/track",
            "निराकरणावर हरकत नोंदवण्यासाठी पोर्टलवर साइन इन करा: " + cfg.portal_url + "/track",
        )

    if nlu.intent == "status_tracking":
        ref = nlu.entities.reference or (arg.upper() if command == "TRACK" else "") or conv.authorized_reference or ""
        case = (
            db.scalar(
                select(Grievance).where(
                    Grievance.owner_id == owner,
                    Grievance.reference == ref,
                    Grievance.sensitive_snapshot.is_(False),
                    Grievance.identity_hiding_snapshot.is_(False),
                )
            )
            if ref
            else None
        )
        if case:
            conv.authorized_reference = case.reference
            return "Status: " + case.status.replace("_", " ")
        return "Sign in to check your grievance. " + cfg.portal_url + "/track"

    if nlu.intent == "grievance_cancellation" and active_draft is not None:
        with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as owned:
            change_draft(owned, owner, active_draft.id, active_draft.version, abandon=True)
        conv.active_draft_id = None
        conv.pending_confirmation = False
        conv.supplied_fields = {}
        conv.missing_fields = []
        return _localized(
            style,
            "Draft cancelled. No grievance was registered.",
            "मसौदा रद्द कर दिया गया। कोई शिकायत दर्ज नहीं की गई।",
            "मसुदा रद्द केला. कोणतीही तक्रार नोंदवली गेली नाही.",
            "Draft cancel kar diya gaya. Koi complaint register nahi hui.",
            "Draft cancel kela. Kontihi takrar nondavli nahi.",
        )

    if nlu.intent == "grievance_confirmation" and active_draft is not None:
        with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as pv_db:
            pv = preview(pv_db, owner, active_draft.id, settings, catalog=True)
        with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as owned:
            grievance = confirm(
                owned,
                owner,
                active_draft.id,
                pv.draft.version,
                pv.preview_token,
                settings,
                receipt_service=True,
            )
        conv.active_draft_id = None
        conv.pending_confirmation = False
        conv.supplied_fields = {}
        conv.missing_fields = []
        conv.authorized_reference = grievance.reference
        return _localized(
            style,
            f"Grievance registered. Reference: {grievance.reference}",
            f"शिकायत दर्ज हो गई। संदर्भ संख्या: {grievance.reference}",
            f"तक्रार नोंदवली गेली. संदर्भ क्रमांक: {grievance.reference}",
            f"Complaint register ho gayi. Reference: {grievance.reference}",
            f"Takrar register zhali. Reference: {grievance.reference}",
        )

    if not 1 <= len(body) <= 10000:
        return HELP

    # Create or update the citizen's active draft through the existing protected draft service.
    with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as owned:
        if active_draft is not None and nlu.intent == "complaint_clarification":
            patch = {
                "locality": nlu.entities.locality or active_draft.locality,
                "taluka": nlu.entities.taluka or active_draft.taluka,
                "language": nlu.language,
            }
            draft = change_draft(
                owned,
                owner,
                active_draft.id,
                active_draft.version,
                changes={k: v for k, v in patch.items() if v is not None},
            )
        else:
            draft = create_draft(
                owned,
                owner,
                DraftCreate(
                    complaint_text=body,
                    locality=nlu.entities.locality,
                    taluka=nlu.entities.taluka,
                    language=nlu.language,
                ),
            )
            conv.active_draft_id = draft.id
            conv.pending_confirmation = False
            conv.supplied_fields = {}

        draft_row = owned.get(GrievanceDraft, draft.id)
        extraction = extract_local(draft_row)
        classification = classify_local(owned, draft_row.complaint_text, catalog=True)
        cat_name = None
        if classification.candidate_category_id:
            cat = owned.get(Category, classification.candidate_category_id)
            cat_name = cat.name if cat else None

    supplied = dict(conv.supplied_fields or {})
    if draft.locality:
        supplied["locality"] = draft.locality
    if draft.taluka:
        supplied["taluka"] = draft.taluka
    if nlu.entities.incident_date:
        supplied["incident_date"] = nlu.entities.incident_date
    elif extraction.incident_date:
        supplied["incident_date"] = extraction.incident_date.isoformat()
    if cat_name:
        supplied["category"] = cat_name
    supplied["urgency"] = nlu.entities.urgency
    conv.supplied_fields = supplied
    missing = [f for f in extraction.missing_information if f not in supplied]
    conv.missing_fields = missing

    draft_url = f"{cfg.portal_url}/draft/{draft.id}"
    if nlu.intent == "emergency_sensitive":
        conv.pending_confirmation = False
        return (
            _localized(
                style,
                "Urgent/sensitive draft saved for human review. Review and submit in the portal:",
                "संवेदनशील/तत्काल मसौदा मानव समीक्षा के लिए सहेजा गया। पोर्टल पर जाँचें:",
                "तात्काळ/संवेदनशील मसुदा मानवी तपासणीसाठी जतन केला. पोर्टलवर तपासा:",
            )
            + f" {draft_url}"
        )

    if not missing:
        conv.pending_confirmation = True
        summary = (
            f"Category: {cat_name or 'Pending review'}, "
            f"Locality: {supplied.get('locality')}, "
            f"Taluka: {supplied.get('taluka')}, "
            f"Date: {supplied.get('incident_date')}"
        )
        return (
            _localized(
                style,
                f"Summary ({summary}). Reply CONFIRM to submit or CANCEL to discard.",
                f"सारांश ({summary})। जमा करने के लिए CONFIRM या रद्द करने के लिए CANCEL लिखें।",
                f"सारांश ({summary}). सादर करण्यासाठी CONFIRM किंवा रद्द करण्यासाठी CANCEL लिहा.",
                f"Summary ({summary}). Submit ke liye CONFIRM ya cancel ke liye CANCEL bhejein.",
                f"Saransh ({summary}). Submit sathi CONFIRM kinva cancel sathi CANCEL pathva.",
            )
            + f" {draft_url}"
        )

    conv.pending_confirmation = False
    return f"{_missing_prompt(style, missing)} {draft_url}"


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


def _voice_error_reply(style: str, error: str | None) -> str:
    if error == "audio_too_large":
        return _localized(
            style,
            "Voice note is too large. Please send a shorter voice note or type your message.",
            "वॉइस नोट बहुत बड़ा है। कृपया छोटा वॉइस नोट भेजें या संदेश लिखें।",
            "व्हॉइस नोट खूप मोठी आहे. कृपया लहान व्हॉइस नोट पाठवा किंवा संदेश लिहा.",
        )
    return _localized(
        style,
        "Could not transcribe that voice note clearly. Please send another voice note or type your message.",
        "वॉइस नोट स्पष्ट नहीं सुनाई दिया। कृपया दोबारा वॉइस नोट भेजें या संदेश लिखें।",
        "व्हॉइस नोट स्पष्ट समजली नाही. कृपया पुन्हा व्हॉइस नोट पाठवा किंवा संदेश लिहा.",
    )


def deliver(
    db: Session,
    cfg: WhatsAppSettings,
    mid: str,
    phone: str,
    body: str,
    sent: int,
    *,
    is_text: bool = True,
    media_id: str | None = None,
) -> bool:
    now = int(time.time())
    if not now - 86400 < sent <= now + 300:
        return True
    key = hashlib.sha256(f"{cfg.phone_number_id}:{mid}".encode()).hexdigest()
    masked = mask_phone(phone)
    needs_voice = False
    voice_style = "en"
    with db.begin():
        db.execute(delete(WhatsAppReceipt).where(WhatsAppReceipt.created < now - 2 * 86400))
        receipt = db.get(WhatsAppReceipt, key, with_for_update=True, populate_existing=True)
        if receipt:
            if (
                receipt.reply is None
                and receipt.status in ("accepted_by_provider", "sent", "delivered", "read", "failed")
            ) or receipt.provider_message_id is not None:
                return True
            if receipt.lease_until > now:
                return False
            if receipt.reply is None and media_id is not None:
                needs_voice = True
                receipt.lease_until = now + 30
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
            if media_id is not None:
                sender = cfg.digest("sender:" + phone)
                db.execute(delete(WhatsAppLink).where(WhatsAppLink.expires <= now))
                link = db.scalar(select(WhatsAppLink).where(WhatsAppLink.sender == sender))
                if not link or sent < link.expires - LINK_DURATION:
                    receipt.reply = (
                        "Link your WhatsApp number in Samadhan AI Settings first. "
                        + cfg.portal_url
                        + "/citizen/settings"
                    )
                    receipt.status = "pending_delivery"
                else:
                    voice_style = link.language
                    needs_voice = True
                    receipt.lease_until = now + 30
            if not needs_voice and receipt.reply is None:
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
        if not needs_voice:
            receipt.lease_until = now + 30

    if needs_voice and media_id is not None:
        # Never hold a database transaction open during Meta media download or Groq STT.
        voice_res = process_voice_note(cfg, media_id)
        with db.begin():
            receipt = db.get(WhatsAppReceipt, key, with_for_update=True, populate_existing=True)
            receipt.status_updated_at = now
            if not voice_res.ok:
                if voice_res.retryable and receipt.attempts + 1 < MAX_ATTEMPTS:
                    receipt.attempts += 1
                    receipt.next_retry_at = now + min(300, 2 ** min(receipt.attempts, 8))
                    receipt.status = "retry_pending"
                    receipt.last_error = voice_res.error
                    receipt.lease_until = 0
                    logger.warning(
                        "whatsapp_voice_retry_pending recipient=%s error=%s attempt=%d",
                        masked,
                        voice_res.error,
                        receipt.attempts,
                    )
                    return False
                receipt.reply = _voice_error_reply(voice_style, voice_res.error)
                receipt.last_error = voice_res.error
                receipt.status = "pending_delivery"
            else:
                try:
                    with db.begin_nested():
                        receipt.reply = reply_for(
                            db, cfg, phone, voice_res.text, now, sent, is_text=True
                        )
                    receipt.status = "pending_delivery"
                except DomainError as exc:
                    if exc.status_code not in (403, 404):
                        raise
                    receipt.reply = "Sign in to the portal for assistance."
                    receipt.status = "pending_delivery"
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
