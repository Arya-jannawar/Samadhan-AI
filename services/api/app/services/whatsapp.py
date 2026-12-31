"""Process authenticated Cloud API deliveries using the existing citizen permissions."""

import hashlib
import logging
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import DomainError
from app.core.whatsapp import WhatsAppSettings
from app.models import (
    ActorAuthorizationVersion,
    Category,
    Department,
    DraftAttachment,
    Grievance,
    GrievanceDraft,
    Role,
    User,
    UserRole,
)
from app.models.casework import CaseDecision
from app.models.department_task import DepartmentTask
from app.models.field_review import FieldReview
from app.models.sla import SlaAdjustment, SlaAlert, SlaClock
from app.models.whatsapp import (
    WhatsAppConversation,
    WhatsAppEvidence,
    WhatsAppLink,
    WhatsAppNotification,
    WhatsAppReceipt,
)
from app.schemas.grievance_draft import DraftCreate
from app.services import casework
from app.services.classification import classify_local
from app.services.extraction import extract_local
from app.services.grievance_draft import change_draft, create_draft, require_read
from app.services.grievance_registration import confirm, preview
from app.services.intent_gate import evaluate_intent_gate
from app.services.omnichannel import get_or_create_memory, is_stale_confirmation, sync_memory_turn
from app.services.privacy_protection import detect_confidential_request
from app.services.whatsapp_media import fetch_and_validate_image, parse_location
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


def _format_grievance_status(
    db: Session, case: Grievance, now: int, cfg: WhatsAppSettings
) -> str:
    status_label = case.status.replace("_", " ")
    cat = db.get(Category, case.category_id) if case.category_id else None
    dept = db.get(Department, case.department_id) if case.department_id else None
    parts = [f"Status: {status_label}", f"Ref: {case.reference}"]
    if cat:
        parts.append(f"Category: {cat.name}")
    if dept:
        parts.append(f"Department: {dept.name}")
    if case.created_at:
        parts.append(f"Submitted: {case.created_at.date().isoformat()}")

    tasks = list(
        db.scalars(select(DepartmentTask).where(DepartmentTask.grievance_id == case.id))
    )
    if tasks:
        done = sum(1 for t in tasks if t.status == "completed")
        parts.append(f"Work orders: {done}/{len(tasks)} completed")

    fv = db.scalar(
        select(FieldReview)
        .where(FieldReview.grievance_id == case.id)
        .order_by(FieldReview.created_at.desc())
        .limit(1)
    )
    if fv:
        parts.append("Field verification: recorded")

    clock = db.get(SlaClock, case.id)
    if clock:
        adj = db.scalar(
            select(SlaAdjustment.deadline)
            .where(SlaAdjustment.grievance_id == case.id)
            .order_by(SlaAdjustment.version.desc())
            .limit(1)
        )
        deadline = adj or clock.original_deadline
        if deadline:
            overdue = deadline < datetime.now(UTC) and case.status not in ("resolved", "closed")
            parts.append(
                f"SLA deadline: {deadline.date().isoformat()}"
                + (" (overdue)" if overdue else "")
            )
    alert = db.scalar(
        select(SlaAlert)
        .where(SlaAlert.grievance_id == case.id)
        .limit(1)
    )
    if alert:
        parts.append(f"Escalation: {alert.kind.replace('_', ' ')}")

    latest_decision = db.scalar(
        select(CaseDecision)
        .where(
            CaseDecision.grievance_id == case.id,
            CaseDecision.action.in_(("resolve", "accept", "dispute")),
        )
        .order_by(CaseDecision.version.desc())
        .limit(1)
    )
    if latest_decision and latest_decision.note:
        parts.append(f"Latest update: {latest_decision.note[:120]}")
    parts.append(f"Portal: {cfg.portal_url}/track")
    return " | ".join(parts)


def _ordinary_grievance(db: Session, owner: str, ref: str) -> Grievance | None:
    return db.scalar(
        select(Grievance).where(
            Grievance.owner_id == owner,
            Grievance.reference == ref,
            Grievance.sensitive_snapshot.is_(False),
            Grievance.identity_hiding_snapshot.is_(False),
        )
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


def _ensure_public_whatsapp_sender(db: Session, sender_digest: str, now: int) -> WhatsAppLink:
    """Provision an isolated per-sender citizen channel identity for public WhatsApp intake."""
    channel_email = f"wa-{sender_digest[:24]}@whatsapp.samadhan.invalid"
    user = db.scalar(select(User).where(User.email == channel_email))
    if user is None:
        citizen_role = db.scalar(
            select(Role).where(Role.code == "citizen", Role.scope_type == "global")
        )
        if citizen_role is None:
            raise DomainError("registration_unavailable", "Citizen role unavailable", 503)
        user = User(
            email=channel_email,
            password_hash="!whatsapp-channel-only",
            display_name="WhatsApp Citizen",
        )
        db.add(user)
        db.flush()
        db.add(ActorAuthorizationVersion(actor_id=user.id, version=1))
        db.add(UserRole(user_id=user.id, role_id=citizen_role.id, scope_type="global"))
        db.flush()
    link = WhatsAppLink(
        owner_id=user.id,
        sender=sender_digest,
        challenge=None,
        expires=now + LINK_DURATION,
        language="en",
    )
    db.add(link)
    db.flush()
    return link


def reply_for(
    db: Session,
    cfg: WhatsAppSettings,
    phone: str,
    body: str,
    now: int,
    sent: int,
    *,
    is_text: bool = True,
    from_voice: bool = False,
) -> str:
    sender = cfg.digest("sender:" + phone)
    db.execute(delete(WhatsAppLink).where(WhatsAppLink.expires <= now))
    link = db.scalar(select(WhatsAppLink).where(WhatsAppLink.sender == sender).with_for_update())
    pieces = body.split(maxsplit=1) if is_text else []
    command = pieces[0].upper() if pieces else ""
    arg = pieces[1] if len(pieces) > 1 else ""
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
        if link is not None:
            db.delete(link)
            db.flush()
        link = _ensure_public_whatsapp_sender(db, sender, now)
    if not is_text:
        return "Only text messages are supported. " + HELP
    owner = link.owner_id
    if body.upper() == "STOP":
        db.execute(
            update(WhatsAppNotification)
            .where(
                WhatsAppNotification.recipient_id == owner,
                WhatsAppNotification.status.in_(("pending", "retry_scheduled", "blocked")),
            )
            .values(status="cancelled", failure_category="unlinked", completed_at=now)
        )
        db.execute(delete(WhatsAppConversation).where(WhatsAppConversation.owner_id == owner))
        db.delete(link)
        return "WhatsApp unlinked."
    require_read(db, owner, owner)
    link.last_inbound_at = now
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

    supplied_map = dict(conv.supplied_fields or {})
    candidates = supplied_map.get("candidate_references") or []
    if (
        isinstance(candidates, list)
        and body.strip().isdigit()
        and 1 <= int(body.strip()) <= len(candidates)
    ):
        chosen_ref = candidates[int(body.strip()) - 1]
        case = _ordinary_grievance(db, owner, chosen_ref)
        supplied_map.pop("candidate_references", None)
        conv.supplied_fields = supplied_map
        if case:
            conv.authorized_reference = case.reference
            return _format_grievance_status(db, case, now, cfg)

    if detect_confidential_request(body) and not supplied_map.get("confidential_ack"):
        supplied_map["confidential_mode"] = True
        supplied_map["confidential_ack"] = True
        conv.supplied_fields = supplied_map
        return _localized(
            style,
            f"Note: WhatsApp exposes your phone number to Meta and this service. Your identity will be hidden from routine officer workflows, or you can submit anonymously on the web portal: {cfg.portal_url}/intake. Send your complaint or reply CONFIRM to proceed confidentially.",
            f"सूचना: WhatsApp पर आपका नंबर सेवा को दिखाई देता है। आपकी पहचान सामान्य अधिकारियों से गोपनीय रखी जाएगी, या पोर्टल पर गुमनाम रूप से दर्ज करें: {cfg.portal_url}/intake",
            f"सूचना: WhatsApp वर तुमचा क्रमांक सेवेला दिसतो. तुमची ओळख नियमित अधिकाऱ्यांपासून गोपनीय ठेवली जाईल, किंवा पोर्टलवर निनावी तक्रार करा: {cfg.portal_url}/intake",
        )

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

    if nlu.intent == "help_request":
        return HELP

    if nlu.intent == "unrelated":
        gate = evaluate_intent_gate(
            body,
            preferred_language=conv.preferred_language,
            preferred_style=style,
            has_active_draft=active_draft is not None,
        )
        return gate.reply

    if nlu.intent == "general_info":
        return _localized(
            style,
            "Samadhan AI helps you save grievance drafts, clarify details, and track cases after portal confirmation. "
            + HELP,
            "समाधान AI आपकी शिकायत का मसौदा सहेजने और स्थिति जानने में मदद करता है। " + HELP,
            "समाधान AI तुमची तक्रार जतन करण्यात आणि स्थिती तपासण्यात मदत करते. " + HELP,
        )

    if nlu.intent == "resolution_dispute":
        ref = nlu.entities.reference or conv.authorized_reference
        case = _ordinary_grievance(db, owner, ref) if ref else None
        if case is None:
            case = db.scalar(
                select(Grievance)
                .where(
                    Grievance.owner_id == owner,
                    Grievance.status == "resolved",
                    Grievance.sensitive_snapshot.is_(False),
                    Grievance.identity_hiding_snapshot.is_(False),
                )
                .order_by(Grievance.created_at.desc())
                .limit(1)
            )
        if case is None:
            latest_any = db.scalar(
                select(Grievance)
                .where(
                    Grievance.owner_id == owner,
                    Grievance.sensitive_snapshot.is_(False),
                    Grievance.identity_hiding_snapshot.is_(False),
                )
                .order_by(Grievance.created_at.desc())
                .limit(1)
            )
            if latest_any and latest_any.status != "resolved":
                return (
                    f"Grievance {latest_any.reference} is currently {latest_any.status.replace('_', ' ')}. "
                    + _format_grievance_status(db, latest_any, now, cfg)
                )
            return "Sign in to check or dispute your grievance: " + cfg.portal_url + "/track"
        if case.status == "reopened":
            return f"Grievance {case.reference} is already reopened for officer review."
        if case.status != "resolved":
            return (
                f"Grievance {case.reference} has status {case.status.replace('_', ' ')} and cannot be disputed here. "
                + cfg.portal_url
                + "/track"
            )
        conv.authorized_reference = case.reference
        conv.current_intent = "dispute_confirmation"
        conv.pending_confirmation = True
        supplied_map["dispute_gid"] = case.id
        supplied_map["dispute_ref"] = case.reference
        supplied_map["dispute_reason"] = body[:500]
        conv.supplied_fields = supplied_map
        return _localized(
            style,
            f"Dispute summary for {case.reference}: \"{body[:140]}\". Reply CONFIRM to submit this dispute or CANCEL to abort.",
            f"{case.reference} के लिए आपत्ति सारांश: \"{body[:140]}\"। जमा करने के लिए CONFIRM या रद्द करने के लिए CANCEL लिखें।",
            f"{case.reference} साठी हरकत सारांश: \"{body[:140]}\". सादर करण्यासाठी CONFIRM किंवा रद्द करण्यासाठी CANCEL लिहा.",
        )

    if nlu.intent == "status_tracking":
        ref = nlu.entities.reference or (arg.upper() if command == "TRACK" else "")
        if ref:
            case = _ordinary_grievance(db, owner, ref)
            if case:
                conv.authorized_reference = case.reference
                return _format_grievance_status(db, case, now, cfg)
            return "Sign in to check your grievance. " + cfg.portal_url + "/track"
        owned_cases = list(
            db.scalars(
                select(Grievance)
                .where(
                    Grievance.owner_id == owner,
                    Grievance.sensitive_snapshot.is_(False),
                    Grievance.identity_hiding_snapshot.is_(False),
                )
                .order_by(Grievance.created_at.desc())
                .limit(5)
            )
        )
        if not owned_cases:
            return "Sign in to check your grievance. " + cfg.portal_url + "/track"
        if len(owned_cases) == 1:
            conv.authorized_reference = owned_cases[0].reference
            return _format_grievance_status(db, owned_cases[0], now, cfg)
        if conv.authorized_reference and re.search(
            r"\b(sla|deadline|overdue|escalat\w*|work order|department|evidence)\b", body, re.I
        ):
            case = _ordinary_grievance(db, owner, conv.authorized_reference)
            if case:
                return _format_grievance_status(db, case, now, cfg)
        supplied_map["candidate_references"] = [c.reference for c in owned_cases]
        conv.supplied_fields = supplied_map
        listing = "; ".join(
            f"{idx}) {c.reference} ({c.status.replace('_', ' ')})"
            for idx, c in enumerate(owned_cases, start=1)
        )
        return _localized(
            style,
            f"Multiple grievances found: {listing}. Reply with the number or TRACK <reference>.",
            f"कई शिकायतें मिलीं: {listing}। कृपया नंबर या TRACK <reference> भेजें।",
            f"अनेक तक्रारी आढळल्या: {listing}. कृपया क्रमांक किंवा TRACK <reference> पाठवा.",
        )

    if supplied_map.get("dispute_gid") and body.strip().upper() in ("CANCEL", "ABORT", "NAKO", "RADD"):
        for k in ("dispute_gid", "dispute_ref", "dispute_reason"):
            supplied_map.pop(k, None)
        conv.supplied_fields = supplied_map
        conv.pending_confirmation = False
        conv.current_intent = "idle"
        return _localized(
            style,
            "Dispute cancelled. Your grievance status was not changed.",
            "आपत्ति रद्द कर दी गई। शिकायत की स्थिति नहीं बदली गई।",
            "हरकत रद्द केली. तक्रारीची स्थिती बदललेली नाही.",
        )

    if supplied_map.get("dispute_gid") and body.strip().upper() in ("CONFIRM", "YES", "SUBMIT", "OK", "HAAN", "HO"):
        dispute_gid = supplied_map["dispute_gid"]
        dispute_reason = supplied_map.get("dispute_reason") or "Citizen reported issue unresolved"
        case = db.get(Grievance, dispute_gid)
        if case is None or case.owner_id != owner or case.status != "resolved":
            for k in ("dispute_gid", "dispute_ref", "dispute_reason"):
                supplied_map.pop(k, None)
            conv.supplied_fields = supplied_map
            conv.pending_confirmation = False
            return "Grievance is no longer in resolved state. " + cfg.portal_url + "/track"
        resolve_decision = db.scalar(
            select(CaseDecision)
            .where(CaseDecision.grievance_id == case.id, CaseDecision.action == "resolve")
            .order_by(CaseDecision.version.desc())
            .limit(1)
        )
        if resolve_decision is None:
            return "Sign in to dispute this resolution in the portal: " + cfg.portal_url + "/track"
        for k in ("dispute_gid", "dispute_ref", "dispute_reason"):
            supplied_map.pop(k, None)
        conv.supplied_fields = supplied_map
        conv.pending_confirmation = False
        conv.current_intent = "idle"
        return f"__DISPUTE_EXEC__:{case.id}:{case.version}:{resolve_decision.id}:{case.reference}:{dispute_reason}"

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
        mem = get_or_create_memory(db, owner, now=now)
        if is_stale_confirmation(mem, active_draft):
            mem.expected_draft_version = active_draft.version
            mem.pending_confirmation = True
            return _localized(
                style,
                f"Your draft was updated on another channel. Please review and reply CONFIRM again: {cfg.portal_url}/draft/{active_draft.id}",
                f"आपका मसौदा दूसरे माध्यम पर अपडेट किया गया है। कृपया जाँचें और फिर से CONFIRM लिखें: {cfg.portal_url}/draft/{active_draft.id}",
                f"तुमचा मसुदा दुसऱ्या माध्यमावर अद्यतनित केला आहे. कृपया तपासा आणि पुन्हा CONFIRM लिहा: {cfg.portal_url}/draft/{active_draft.id}",
            )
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
        db.execute(
            update(WhatsAppNotification)
            .where(
                WhatsAppNotification.draft_id == active_draft.id,
                WhatsAppNotification.status.in_(("pending", "retry_scheduled", "blocked")),
            )
            .values(status="cancelled", failure_category="superseded", completed_at=now)
        )
        conv.active_draft_id = None
        conv.pending_confirmation = False
        conv.supplied_fields = {}
        conv.missing_fields = []
        conv.authorized_reference = grievance.reference
        from app.services.whatsapp_notifications import enqueue_notification

        enqueue_notification(
            db,
            cfg,
            idempotency_key=f"registration_ack:{grievance.id}",
            recipient_id=owner,
            notification_type="registration_ack",
            grievance_id=grievance.id,
            reference=grievance.reference,
            now=now,
        )
        sync_memory_turn(
            db,
            owner,
            channel="whatsapp",
            intent="grievance_confirmation",
            language=nlu.language,
            pending_confirmation=False,
            grievance_ref=grievance.reference,
            now=now,
        )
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

    if nlu.intent != "emergency_sensitive":
        gate = evaluate_intent_gate(
            body,
            preferred_language=conv.preferred_language,
            preferred_style=style,
            has_active_draft=active_draft is not None,
        )
        if not gate.allow_draft_creation:
            return gate.reply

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

    # Attach any pending unlinked image/location evidence for this owner to the newly created draft
    db.execute(
        select(WhatsAppEvidence).where(
            WhatsAppEvidence.owner_id == owner, WhatsAppEvidence.draft_id.is_(None)
        )
    )
    pending_ev = list(
        db.scalars(
            select(WhatsAppEvidence).where(
                WhatsAppEvidence.owner_id == owner, WhatsAppEvidence.draft_id.is_(None)
            )
        )
    )
    for ev in pending_ev:
        ev.draft_id = draft.id
        if ev.evidence_type == "image" and ev.content is not None and ev.media_type:
            if db.get(DraftAttachment, draft.id) is None:
                db.add(DraftAttachment(draft_id=draft.id, media_type=ev.media_type, content=ev.content))

    photo_count = db.scalar(
        select(func.count(WhatsAppEvidence.id)).where(
            WhatsAppEvidence.draft_id == draft.id, WhatsAppEvidence.evidence_type == "image"
        )
    ) or 0
    has_loc = db.scalar(
        select(WhatsAppEvidence.id).where(
            WhatsAppEvidence.draft_id == draft.id, WhatsAppEvidence.evidence_type == "location"
        )
    )

    draft_url = f"{cfg.portal_url}/draft/{draft.id}"
    voice_prefix = f'Transcript: "{body[:200]}"\n' if from_voice else ""
    if nlu.intent == "emergency_sensitive":
        conv.pending_confirmation = False
        return (
            voice_prefix
            + _localized(
                style,
                "Urgent/sensitive draft saved for human review. Review and submit in the portal:",
                "संवेदनशील/तत्काल मसौदा मानव समीक्षा के लिए सहेजा गया। पोर्टल पर जाँचें:",
                "तात्काळ/संवेदनशील मसुदा मानवी तपासणीसाठी जतन केला. पोर्टलवर तपासा:",
            )
            + f" {draft_url}"
        )

    if not missing:
        conv.pending_confirmation = True
        sync_memory_turn(
            db,
            owner,
            channel="whatsapp",
            intent=nlu.intent,
            language=nlu.language,
            draft_id=draft.id,
            draft_version=draft.version,
            supplied=supplied,
            missing=[],
            pending_confirmation=True,
            now=now,
        )
        summary = (
            f"Category: {cat_name or 'Pending review'}, "
            f"Locality: {supplied.get('locality')}, "
            f"Taluka: {supplied.get('taluka')}, "
            f"Date: {supplied.get('incident_date')}, "
            f"Photos: {photo_count}"
            + (", Location: shared" if has_loc else "")
        )
        return (
            voice_prefix
            + _localized(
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
    sync_memory_turn(
        db,
        owner,
        channel="whatsapp",
        intent=nlu.intent,
        language=nlu.language,
        draft_id=draft.id,
        draft_version=draft.version,
        supplied=supplied,
        missing=missing,
        pending_confirmation=False,
        now=now,
    )
    return f"{voice_prefix}{_missing_prompt(style, missing)} {draft_url}"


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


def _image_error_reply(style: str, error: str | None) -> str:
    if error == "image_too_large":
        return _localized(
            style,
            "Image exceeds the 2 MiB limit. Please send a smaller JPEG or PNG photo.",
            "छवि 2 MiB सीमा से अधिक है। कृपया छोटी JPEG या PNG फ़ोटो भेजें।",
            "फोटो 2 MiB मर्यादेपेक्षा मोठा आहे. कृपया लहान JPEG किंवा PNG फोटो पाठवा.",
        )
    return _localized(
        style,
        "Only valid JPEG or PNG photos are supported. Please send a valid photo or describe your issue in text.",
        "केवल वैध JPEG या PNG फ़ोटो समर्थित हैं। कृपया सही फ़ोटो भेजें या समस्या लिखें।",
        "फक्त वैध JPEG किंवा PNG फोटो समर्थित आहेत. कृपया योग्य फोटो पाठवा किंवा तक्रार लिहा.",
    )


def _store_image_evidence(
    db: Session,
    owner: str,
    draft_id: str | None,
    mid: str,
    caption: str,
    img_res,
    now: int,
) -> bool:
    """Persist image evidence if not a duplicate SHA-256 on the same draft. Returns True if stored."""
    if draft_id is not None:
        dup = db.scalar(
            select(WhatsAppEvidence.id).where(
                WhatsAppEvidence.draft_id == draft_id,
                WhatsAppEvidence.sha256 == img_res.sha256,
            )
        )
        if dup is not None:
            return False
    ev = WhatsAppEvidence(
        id=str(uuid4()),
        draft_id=draft_id,
        owner_id=owner,
        evidence_type="image",
        provider_message_id=mid,
        sha256=img_res.sha256,
        media_type=img_res.media_type,
        content=img_res.content,
        caption=caption or None,
        ai_observation=img_res.analysis.observation if img_res.analysis else None,
        ai_category=img_res.analysis.category if img_res.analysis else None,
        ai_confidence=img_res.analysis.confidence if img_res.analysis else None,
        verification_status="unverified",
        created_at=now,
    )
    db.add(ev)
    if draft_id is not None and db.get(DraftAttachment, draft_id) is None:
        db.add(DraftAttachment(draft_id=draft_id, media_type=img_res.media_type, content=img_res.content))
    return True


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
    kind: str | None = None,
    location_payload: dict | None = None,
) -> bool:
    if kind is None:
        if media_id is not None:
            kind = "audio"
        elif location_payload is not None:
            kind = "location"
        else:
            kind = "text" if is_text else "unsupported"
    now = int(time.time())
    if not now - 86400 < sent <= now + 300:
        return True
    key = hashlib.sha256(f"{cfg.phone_number_id}:{mid}".encode()).hexdigest()
    masked = mask_phone(phone)
    needs_external_media = kind in ("audio", "image") and media_id is not None
    voice_style = "en"
    owner_id_for_media = None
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
            if receipt.reply is None and needs_external_media:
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
            if needs_external_media or kind == "location":
                sender = cfg.digest("sender:" + phone)
                db.execute(delete(WhatsAppLink).where(WhatsAppLink.expires <= now))
                link = db.scalar(select(WhatsAppLink).where(WhatsAppLink.sender == sender))
                if not link or sent < link.expires - LINK_DURATION:
                    if link is not None:
                        db.delete(link)
                        db.flush()
                    link = _ensure_public_whatsapp_sender(db, sender, now)
                if link:
                    voice_style = link.language
                    owner_id_for_media = link.owner_id
                    if needs_external_media:
                        receipt.lease_until = now + 30
                    elif kind == "location":
                        loc = parse_location(location_payload or {})
                        if loc is None:
                            receipt.reply = _localized(
                                voice_style,
                                "Invalid location coordinates. Please share a valid location or type your locality and taluka.",
                                "अमान्य स्थान निर्देशांक। कृपया सही स्थान साझा करें या मोहल्ला और तालुका लिखें।",
                                "अवैध स्थान निर्देशांक. कृपया योग्य स्थान पाठवा किंवा परिसर व तालुका लिहा.",
                            )
                        else:
                            conv = _get_or_create_conversation(db, link.owner_id, link.language, now)
                            target_draft = None
                            if conv.active_draft_id:
                                d = db.get(GrievanceDraft, conv.active_draft_id)
                                if d and d.owner_id == link.owner_id and d.state not in ("confirmed", "abandoned"):
                                    target_draft = d
                            db.add(
                                WhatsAppEvidence(
                                    id=str(uuid4()),
                                    draft_id=target_draft.id if target_draft else None,
                                    owner_id=link.owner_id,
                                    evidence_type="location",
                                    provider_message_id=mid,
                                    latitude=loc.latitude,
                                    longitude=loc.longitude,
                                    location_name=loc.name,
                                    address=loc.address,
                                    verification_status="unverified",
                                    created_at=now,
                                )
                            )
                            if target_draft is not None and (loc.locality_hint or loc.taluka_hint):
                                with Session(bind=db.connection(), join_transaction_mode="create_savepoint") as owned:
                                    change_draft(
                                        owned,
                                        link.owner_id,
                                        target_draft.id,
                                        target_draft.version,
                                        changes={
                                            k: v
                                            for k, v in {
                                                "locality": loc.locality_hint or target_draft.locality,
                                                "taluka": loc.taluka_hint or target_draft.taluka,
                                            }.items()
                                            if v is not None
                                        },
                                    )
                            if loc.locality_hint and loc.taluka_hint:
                                receipt.reply = _localized(
                                    voice_style,
                                    f"Location saved ({loc.locality_hint}, {loc.taluka_hint}). Please confirm or describe your grievance.",
                                    f"स्थान सहेजा गया ({loc.locality_hint}, {loc.taluka_hint})। कृपया पुष्टि करें या शिकायत लिखें।",
                                    f"स्थान जतन केले ({loc.locality_hint}, {loc.taluka_hint}). कृपया पुष्टी करा किंवा तक्रार लिहा.",
                                )
                            else:
                                receipt.reply = _localized(
                                    voice_style,
                                    "Location received. Please confirm your locality and taluka"
                                    + ("." if target_draft else ", and describe your grievance."),
                                    "स्थान प्राप्त हुआ। कृपया अपना मोहल्ला और तालुका बताएं।",
                                    "स्थान मिळाले. कृपया तुमचा परिसर आणि तालुका कळवा.",
                                )
                        receipt.status = "pending_delivery"
            if not needs_external_media and receipt.reply is None:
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
        if not needs_external_media:
            receipt.lease_until = now + 30

    if needs_external_media and media_id is not None and kind == "audio":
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
                            db, cfg, phone, voice_res.text, now, sent, is_text=True, from_voice=True
                        )
                    receipt.status = "pending_delivery"
                except DomainError as exc:
                    if exc.status_code not in (403, 404):
                        raise
                    receipt.reply = "Sign in to the portal for assistance."
                    receipt.status = "pending_delivery"
            reply = receipt.reply
            receipt.lease_until = now + 30

    if needs_external_media and media_id is not None and kind == "image":
        img_res = fetch_and_validate_image(cfg, media_id)
        with db.begin():
            receipt = db.get(WhatsAppReceipt, key, with_for_update=True, populate_existing=True)
            receipt.status_updated_at = now
            if not img_res.ok:
                if img_res.retryable and receipt.attempts + 1 < MAX_ATTEMPTS:
                    receipt.attempts += 1
                    receipt.next_retry_at = now + min(300, 2 ** min(receipt.attempts, 8))
                    receipt.status = "retry_pending"
                    receipt.last_error = img_res.error
                    receipt.lease_until = 0
                    return False
                receipt.reply = _image_error_reply(voice_style, img_res.error)
                receipt.last_error = img_res.error
                receipt.status = "pending_delivery"
            else:
                conv = _get_or_create_conversation(db, owner_id_for_media, voice_style, now)
                active_draft = None
                if conv.active_draft_id:
                    d = db.get(GrievanceDraft, conv.active_draft_id)
                    if d and d.owner_id == owner_id_for_media and d.state not in ("confirmed", "abandoned"):
                        active_draft = d
                if body:
                    with db.begin_nested():
                        receipt.reply = reply_for(db, cfg, phone, body, now, sent, is_text=True)
                    db.flush()
                    if conv.active_draft_id:
                        _store_image_evidence(
                            db, owner_id_for_media, conv.active_draft_id, mid, body, img_res, now
                        )
                elif active_draft is not None:
                    stored = _store_image_evidence(
                        db, owner_id_for_media, active_draft.id, mid, "", img_res, now
                    )
                    count = db.scalar(
                        select(func.count(WhatsAppEvidence.id)).where(
                            WhatsAppEvidence.draft_id == active_draft.id,
                            WhatsAppEvidence.evidence_type == "image",
                        )
                    ) or 0
                    receipt.reply = (
                        _localized(
                            voice_style,
                            f"Photo attached ({count} total on draft). Reply with missing details or CONFIRM.",
                            f"फ़ोटो संलग्न की गई (कुल {count})। कृपया विवरण या CONFIRM लिखें।",
                            f"फोटो जोडला (एकूण {count}). कृपया तपशील किंवा CONFIRM लिहा.",
                        )
                        if stored
                        else _localized(
                            voice_style,
                            "This photo is already attached to your draft.",
                            "यह फ़ोटो पहले से आपके मसौदे में संलग्न है।",
                            "हा फोटो आधीच तुमच्या मसुद्याला जोडलेला आहे.",
                        )
                    )
                else:
                    _store_image_evidence(db, owner_id_for_media, None, mid, "", img_res, now)
                    obs = (
                        f" AI observation: {img_res.analysis.observation}."
                        if img_res.analysis
                        else ""
                    )
                    receipt.reply = _localized(
                        voice_style,
                        f"Photo saved as evidence.{obs} Please describe the issue in text or voice.",
                        f"फ़ोटो साक्ष्य के रूप में सहेजी गई।{obs} कृपया समस्या लिखकर या बोलकर बताएं।",
                        f"फोटो पुरावा म्हणून जतन केला.{obs} कृपया तक्रार लिहून किंवा बोलून कळवा.",
                    )
                receipt.status = "pending_delivery"
            reply = receipt.reply
            receipt.lease_until = now + 30
    if reply and reply.startswith("__DISPUTE_EXEC__:"):
        _, d_gid, d_ver, d_res, d_ref, d_note = reply.split(":", 5)
        sender_digest = cfg.digest("sender:" + phone)
        with db.begin():
            link_row = db.scalar(
                select(WhatsAppLink).where(WhatsAppLink.sender == sender_digest)
            )
            conv_row = (
                db.get(WhatsAppConversation, link_row.owner_id) if link_row else None
            )
            d_style = conv_row.reply_style if conv_row else "en"
            try:
                casework.apply_change(
                    db,
                    link_row.owner_id,
                    d_gid,
                    None,
                    casework.Command(
                        action="dispute",
                        version=int(d_ver),
                        resolution=d_res,
                        note=d_note,
                        confirmed=True,
                    ),
                    str(uuid4()),
                )
                reply = _localized(
                    d_style,
                    f"Dispute submitted. Grievance {d_ref} is now reopened for officer review.",
                    f"आपत्ति दर्ज हो गई। शिकायत {d_ref} को पुनः समीक्षा के लिए खोला गया है।",
                    f"हरकत नोंदवली गेली. तक्रार {d_ref} पुन्हा तपासणीसाठी उघडली आहे.",
                )
            except DomainError:
                reply = "Grievance is no longer in resolved state. " + cfg.portal_url + "/track"
            rec = db.get(WhatsAppReceipt, key, with_for_update=True, populate_existing=True)
            if rec:
                rec.reply = reply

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
        if receipt and STATUS_RANK[status] > STATUS_RANK.get(receipt.status, -1):
            receipt.status = status
            receipt.status_updated_at = stamp
            if status == "failed" and error_detail:
                receipt.last_error = error_detail[:256]
        from app.services.whatsapp_notifications import record_notification_status

        record_notification_status(db, wamid, status, stamp, error_detail)
