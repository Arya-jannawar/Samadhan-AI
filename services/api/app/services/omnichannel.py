"""Unified omnichannel adapter, persistent cross-channel memory, fallback routing, and timelines."""

import time
from collections.abc import Callable
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.gmail import GmailSettings
from app.core.whatsapp import WhatsAppSettings
from app.models import AuditEvent, DraftAttachment, Grievance, GrievanceDraft, User
from app.models.casework import CaseDecision
from app.models.department_task import DepartmentTask
from app.models.sla import SlaAlert
from app.models.whatsapp import (
    CommunicationPreference,
    OmnichannelMemory,
    WhatsAppEvidence,
    WhatsAppLink,
    WhatsAppNotification,
)
from app.schemas.omnichannel import ChannelMessage, ChannelName, MessageKind
from app.services.authorization import authorize
from app.services.grievance_draft import EDITABLE, inaccessible, require_read


def normalize_channel_message(
    *,
    channel: ChannelName,
    conversation_id: str,
    message_type: MessageKind,
    content: str = "",
    citizen_id: str | None = None,
    provider_message_id: str | None = None,
    language: str = "en",
    attachment_refs: list[str] | None = None,
    location: dict | None = None,
    timestamp: int | None = None,
    auth_verified: bool = False,
    status: str = "received",
    metadata: dict | None = None,
) -> ChannelMessage:
    return ChannelMessage(
        internal_message_id=str(uuid4()),
        provider_message_id=provider_message_id,
        channel=channel,
        citizen_id=citizen_id,
        conversation_id=conversation_id,
        message_type=message_type,
        content=content,
        language=language,
        attachment_refs=attachment_refs or [],
        location=location,
        timestamp=int(time.time()) if timestamp is None else timestamp,
        auth_verified=auth_verified,
        status=status,
        metadata=metadata or {},
    )


def get_or_create_memory(db: Session, owner_id: str, now: int | None = None) -> OmnichannelMemory:
    ts = int(time.time()) if now is None else now
    mem = db.get(OmnichannelMemory, owner_id, with_for_update=True)
    if mem is None:
        mem = OmnichannelMemory(
            owner_id=owner_id,
            preferred_language="en",
            expected_draft_version=0,
            current_intent="idle",
            supplied_fields={},
            missing_fields=[],
            pending_confirmation=False,
            last_channel="web",
            recent_turns=[],
            updated_at=ts,
        )
        db.add(mem)
        db.flush()
    return mem


def sync_memory_turn(
    db: Session,
    owner_id: str,
    *,
    channel: str,
    intent: str,
    language: str = "en",
    draft_id: str | None = None,
    draft_version: int = 0,
    supplied: dict | None = None,
    missing: list[str] | None = None,
    pending_confirmation: bool = False,
    grievance_ref: str | None = None,
    now: int | None = None,
) -> OmnichannelMemory:
    ts = int(time.time()) if now is None else now
    mem = get_or_create_memory(db, owner_id, now=ts)
    mem.preferred_language = language if language in ("en", "hi", "mr") else mem.preferred_language
    mem.current_intent = intent
    mem.last_channel = channel
    if draft_id is not None:
        mem.active_draft_id = draft_id
        mem.expected_draft_version = draft_version
    elif intent in ("grievance_confirmation", "grievance_cancellation"):
        mem.active_draft_id = None
        mem.expected_draft_version = 0
    if supplied is not None:
        mem.supplied_fields = dict(supplied)
    if missing is not None:
        mem.missing_fields = list(missing)
    mem.pending_confirmation = pending_confirmation
    if grievance_ref is not None:
        mem.last_grievance_ref = grievance_ref
    turns = list(mem.recent_turns or [])
    turns.append(
        {
            "channel": channel,
            "intent": intent,
            "timestamp": ts,
            "draft_id": draft_id or mem.active_draft_id,
            "grievance_ref": grievance_ref,
        }
    )
    mem.recent_turns = turns[-15:]
    mem.updated_at = ts
    db.flush()
    return mem


def is_stale_confirmation(mem: OmnichannelMemory, draft: GrievanceDraft) -> bool:
    return bool(
        mem.pending_confirmation
        and mem.active_draft_id == draft.id
        and mem.expected_draft_version > 0
        and draft.version != mem.expected_draft_version
    )


def dispatch_with_fallback(
    db: Session,
    wa_cfg: WhatsAppSettings,
    gmail_cfg: GmailSettings,
    *,
    recipient_id: str,
    notification_type: str,
    grievance_id: str,
    reference: str,
    phone_for_recipient: Callable[[str], str | None],
    now: int | None = None,
) -> dict[str, str]:
    """Attempt WhatsApp notification; fall back to authorized Gmail channel if WhatsApp fails/blocks."""
    from app.services.gmail import enqueue_email_notification
    from app.services.whatsapp_notifications import enqueue_notification, process_outbox

    ts = int(time.time()) if now is None else now
    pref = db.get(CommunicationPreference, recipient_id)
    channel_pref = pref.preferred_channel if pref else "both"
    email_allowed = pref is None or (pref.email_opted_in and channel_pref != "whatsapp")
    wa_allowed = pref is None or (pref.whatsapp_opted_in and channel_pref != "email")

    if wa_allowed:
        wa_row = enqueue_notification(
            db,
            wa_cfg,
            idempotency_key=f"omni:wa:{notification_type}:{grievance_id}",
            recipient_id=recipient_id,
            notification_type=notification_type,
            grievance_id=grievance_id,
            reference=reference,
            now=ts,
        )
        if wa_row is not None and wa_row.status == "pending":
            process_outbox(db, wa_cfg, phone_for_recipient=phone_for_recipient, now=ts)
            db.refresh(wa_row)
            if wa_row.status in ("sent", "delivered", "read"):
                return {"channel": "whatsapp", "status": wa_row.status}

    if email_allowed:
        user = db.get(User, recipient_id)
        if user and user.email:
            em_row = enqueue_email_notification(
                db,
                gmail_cfg,
                idempotency_key=f"omni:email:{notification_type}:{grievance_id}",
                recipient_id=recipient_id,
                recipient_email=user.email,
                notification_type=notification_type,
                grievance_id=grievance_id,
                reference=reference,
                now=ts,
            )
            if em_row is not None and em_row.status == "pending":
                return {"channel": "email_fallback", "status": em_row.status}

    return {"channel": "portal_only", "status": "retained_in_portal"}


def build_citizen_omnichannel_view(db: Session, owner_id: str) -> dict:
    require_read(db, owner_id, owner_id)
    user = db.get(User, owner_id)
    wa_link = db.get(WhatsAppLink, owner_id)
    pref = db.get(CommunicationPreference, owner_id)
    mem = db.get(OmnichannelMemory, owner_id)
    drafts = list(
        db.scalars(
            select(GrievanceDraft)
            .where(GrievanceDraft.owner_id == owner_id, GrievanceDraft.state.in_(EDITABLE))
            .order_by(GrievanceDraft.updated_at.desc())
            .limit(20)
        )
    )
    notifs = list(
        db.scalars(
            select(WhatsAppNotification)
            .where(WhatsAppNotification.recipient_id == owner_id)
            .order_by(WhatsAppNotification.created_at.desc())
            .limit(30)
        )
    )
    ev_rows = list(
        db.scalars(
            select(WhatsAppEvidence)
            .where(WhatsAppEvidence.owner_id == owner_id)
            .order_by(WhatsAppEvidence.created_at.desc())
            .limit(30)
        )
    )
    return {
        "channels": {
            "web": {"connected": True},
            "email": {"connected": bool(user and user.email), "address": user.email if user else None},
            "whatsapp": {
                "connected": bool(wa_link and wa_link.sender and wa_link.expires > int(time.time())),
                "opted_in": wa_link.opted_in if wa_link else False,
            },
        },
        "preferences": {
            "preferred_channel": pref.preferred_channel if pref else "both",
            "preferred_language": pref.preferred_language if pref else (mem.preferred_language if mem else "en"),
            "email_opted_in": pref.email_opted_in if pref else True,
            "whatsapp_opted_in": pref.whatsapp_opted_in if pref else True,
        },
        "memory": {
            "active_draft_id": mem.active_draft_id if mem else None,
            "expected_draft_version": mem.expected_draft_version if mem else 0,
            "current_intent": mem.current_intent if mem else "idle",
            "last_channel": mem.last_channel if mem else "web",
            "pending_confirmation": mem.pending_confirmation if mem else False,
            "supplied_fields": mem.supplied_fields if mem else {},
            "missing_fields": mem.missing_fields if mem else [],
            "last_grievance_ref": mem.last_grievance_ref if mem else None,
            "recent_turns": mem.recent_turns if mem else [],
        },
        "active_drafts": [
            {"id": d.id, "version": d.version, "state": d.state, "language": d.language}
            for d in drafts
        ],
        "evidence": [
            {
                "id": e.id,
                "draft_id": e.draft_id,
                "evidence_type": e.evidence_type,
                "sha256": e.sha256,
                "created_at": e.created_at,
            }
            for e in ev_rows
        ],
        "notifications": [
            {
                "id": n.id,
                "channel": n.channel,
                "notification_type": n.notification_type,
                "status": n.status,
                "grievance_id": n.grievance_id,
                "created_at": n.created_at,
            }
            for n in notifs
        ],
    }


def build_officer_timeline(db: Session, actor_id: str, grievance_id: str) -> dict:
    case = db.get(Grievance, grievance_id)
    if case is None:
        raise inaccessible()
    if case.owner_id == actor_id:
        require_read(db, actor_id, case.owner_id)
    elif not (
        case.department_id is not None
        and authorize(
            db, actor_id, "grievance.read_department", department_id=case.department_id
        ).allowed
    ):
        raise inaccessible()

    decisions = list(
        db.scalars(
            select(CaseDecision)
            .where(CaseDecision.grievance_id == case.id)
            .order_by(CaseDecision.version.asc())
        )
    )
    tasks = list(
        db.scalars(select(DepartmentTask).where(DepartmentTask.grievance_id == case.id))
    )
    alerts = list(db.scalars(select(SlaAlert).where(SlaAlert.grievance_id == case.id)))
    notifs = list(
        db.scalars(
            select(WhatsAppNotification)
            .where(WhatsAppNotification.grievance_id == case.id)
            .order_by(WhatsAppNotification.created_at.asc())
        )
    )
    audits = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.target_id == case.id)
            .order_by(AuditEvent.created_at.asc())
            .limit(50)
        )
    )
    evidence = (
        list(
            db.scalars(
                select(WhatsAppEvidence).where(WhatsAppEvidence.draft_id == case.source_draft_id)
            )
        )
        if case.source_draft_id
        else []
    )
    has_primary_att = (
        db.get(DraftAttachment, case.source_draft_id) is not None if case.source_draft_id else False
    )
    return {
        "grievance_id": case.id,
        "reference": case.reference,
        "status": case.status,
        "channels_used": sorted({n.channel for n in notifs} | ({"whatsapp"} if evidence else {"web"})),
        "decisions": [
            {"version": d.version, "action": d.action, "created_at": d.created_at.isoformat()}
            for d in decisions
        ],
        "tasks": [{"id": t.id, "kind": t.kind, "status": t.status} for t in tasks],
        "sla_alerts": [{"id": a.id, "kind": a.kind} for a in alerts],
        "notifications": [
            {
                "id": n.id,
                "channel": n.channel,
                "type": n.notification_type,
                "status": n.status,
                "created_at": n.created_at,
            }
            for n in notifs
        ],
        "evidence_count": len(evidence) + (1 if has_primary_att and not evidence else 0),
        "audit_actions": [a.action for a in audits],
    }
