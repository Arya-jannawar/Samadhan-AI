"""Event-driven WhatsApp notifications, SLA reminders, escalation alerts, and outbox worker."""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.whatsapp import WhatsAppSettings
from app.models import AuditEvent, Grievance, GrievanceDraft
from app.models.department_task import DepartmentTask
from app.models.sla import SlaAdjustment, SlaAlert, SlaClock
from app.models.whatsapp import WhatsAppConversation, WhatsAppLink, WhatsAppNotification
from app.services.whatsapp import SendResult, mask_phone, send_text

logger = logging.getLogger(__name__)

MAX_RETRIES = 5
DELIVERY_RANK = {
    "pending": 0,
    "retry_scheduled": 0,
    "processing": 1,
    "blocked": 2,
    "sent": 3,
    "delivered": 4,
    "read": 5,
    "failed": 6,
    "cancelled": 7,
}


def format_notification(
    notification_type: str,
    language: str,
    *,
    reference: str | None = None,
    detail: str | None = None,
    portal_url: str = "",
    sensitive: bool = False,
) -> str:
    lang = language if language in ("en", "hi", "mr") else "en"
    if sensitive:
        return {
            "en": f"There is an update on your grievance. Sign in to the portal to view details: {portal_url}/track",
            "hi": f"आपकी शिकायत पर नया अपडेट है। विवरण देखने के लिए पोर्टल पर साइन इन करें: {portal_url}/track",
            "mr": f"तुमच्या तक्रारीवर नवीन अपडेट आहे. तपशील पाहण्यासाठी पोर्टलवर साइन इन करा: {portal_url}/track",
        }[lang]

    ref_part = f" ({reference})" if reference else ""
    det_part = f" {detail}" if detail else ""
    templates = {
        "registration_ack": {
            "en": f"Grievance registered{ref_part}.{det_part} Track anytime in the portal: {portal_url}/track",
            "hi": f"शिकायत दर्ज हो गई{ref_part}।{det_part} पोर्टल पर स्थिति देखें: {portal_url}/track",
            "mr": f"तक्रार नोंदवली गेली{ref_part}.{det_part} पोर्टलवर स्थिती पहा: {portal_url}/track",
        },
        "department_assigned": {
            "en": f"Your grievance{ref_part} has been assigned to a department.{det_part}",
            "hi": f"आपकी शिकायत{ref_part} विभाग को सौंप दी गई है।{det_part}",
            "mr": f"तुमची तक्रार{ref_part} विभागाकडे सोपवली आहे.{det_part}",
        },
        "work_initiated": {
            "en": f"Work has started on your grievance{ref_part}.{det_part}",
            "hi": f"आपकी शिकायत{ref_part} पर कार्य शुरू हो गया है।{det_part}",
            "mr": f"तुमच्या तक्रारीवर{ref_part} काम सुरू झाले आहे.{det_part}",
        },
        "field_verification_completed": {
            "en": f"Field verification completed for grievance{ref_part}.{det_part}",
            "hi": f"शिकायत{ref_part} का क्षेत्रीय सत्यापन पूरा हुआ।{det_part}",
            "mr": f"तक्रार{ref_part} ची क्षेत्रीय पडताळणी पूर्ण झाली.{det_part}",
        },
        "resolution": {
            "en": f"Your grievance{ref_part} has been marked resolved.{det_part} Review in portal: {portal_url}/track",
            "hi": f"आपकी शिकायत{ref_part} का समाधान दर्ज किया गया है।{det_part} पोर्टल पर जाँचें: {portal_url}/track",
            "mr": f"तुमची तक्रार{ref_part} निराकरण झाल्याचे नोंदवले आहे.{det_part} पोर्टलवर तपासा: {portal_url}/track",
        },
        "dispute_ack": {
            "en": f"Dispute acknowledged for grievance{ref_part}. It is now reopened for review.",
            "hi": f"शिकायत{ref_part} पर आपकी आपत्ति दर्ज की गई। इसे पुनः समीक्षा के लिए खोला गया है।",
            "mr": f"तक्रार{ref_part} वरील हरकत नोंदवली आहे. पुन्हा तपासणीसाठी उघडली आहे.",
        },
        "reopened": {
            "en": f"Grievance{ref_part} has been reopened.{det_part}",
            "hi": f"शिकायत{ref_part} को पुनः खोला गया है।{det_part}",
            "mr": f"तक्रार{ref_part} पुन्हा उघडली आहे.{det_part}",
        },
        "closed": {
            "en": f"Grievance{ref_part} has been closed.{det_part}",
            "hi": f"शिकायत{ref_part} बंद कर दी गई है।{det_part}",
            "mr": f"तक्रार{ref_part} बंद करण्यात आली आहे.{det_part}",
        },
        "missing_info_reminder": {
            "en": f"Reminder: your grievance draft still needs missing details.{det_part} Reply here or open: {portal_url}/dashboard",
            "hi": f"अनुस्मारक: आपके शिकायत मसौदे में कुछ जानकारी शेष है।{det_part}",
            "mr": f"स्मरणपत्र: तुमच्या तक्रार मसुद्यात काही माहिती बाकी आहे.{det_part}",
        },
        "draft_confirmation_reminder": {
            "en": f"Reminder: your grievance draft is ready for confirmation. Reply CONFIRM or CANCEL, or review in {portal_url}/dashboard",
            "hi": "अनुस्मारक: आपका शिकायत मसौदा पुष्टि के लिए तैयार है। CONFIRM या CANCEL लिखें।",
            "mr": "स्मरणपत्र: तुमचा तक्रार मसुदा पुष्टीसाठी तयार आहे. CONFIRM किंवा CANCEL लिहा.",
        },
        "sla_warning": {
            "en": f"SLA notice for grievance{ref_part}: deadline is approaching.{det_part}",
            "hi": f"शिकायत{ref_part} के लिए SLA सूचना: समय सीमा निकट है।{det_part}",
            "mr": f"तक्रार{ref_part} साठी SLA सूचना: मुदत जवळ आली आहे.{det_part}",
        },
        "sla_breach_escalation": {
            "en": f"SLA breach alert for grievance{ref_part}.{det_part} Escalation review is required.",
            "hi": f"शिकायत{ref_part} की SLA समय सीमा समाप्त हो गई है।{det_part}",
            "mr": f"तक्रार{ref_part} ची SLA मुदत संपली आहे.{det_part}",
        },
        "task_overdue_reminder": {
            "en": f"Department task overdue for grievance{ref_part}.{det_part}",
            "hi": f"शिकायत{ref_part} का विभागीय कार्य लंबित है।{det_part}",
            "mr": f"तक्रार{ref_part} चे विभागीय काम प्रलंबित आहे.{det_part}",
        },
    }
    entry = templates.get(notification_type)
    if entry:
        return entry[lang]
    return {
        "en": f"Update on grievance{ref_part}.{det_part} Check portal: {portal_url}/track",
        "hi": f"शिकायत{ref_part} पर अपडेट।{det_part} पोर्टल देखें: {portal_url}/track",
        "mr": f"तक्रार{ref_part} वर अपडेट.{det_part} पोर्टल पहा: {portal_url}/track",
    }[lang]


def enqueue_notification(
    db: Session,
    cfg: WhatsAppSettings,
    *,
    idempotency_key: str,
    recipient_id: str,
    notification_type: str,
    grievance_id: str | None = None,
    draft_id: str | None = None,
    reference: str | None = None,
    detail: str | None = None,
    template_name: str | None = None,
    template_params: list | None = None,
    scheduled_at: int | None = None,
    sensitive: bool = False,
    now: int | None = None,
) -> WhatsAppNotification | None:
    ts = int(time.time()) if now is None else now
    existing = db.scalar(
        select(WhatsAppNotification).where(WhatsAppNotification.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return existing

    link = db.get(WhatsAppLink, recipient_id)
    if link is None or not link.sender or link.expires <= ts:
        return None
    conv = db.get(WhatsAppConversation, recipient_id)
    lang = (conv.preferred_language if conv else link.language) or "en"
    body = format_notification(
        notification_type,
        lang,
        reference=reference,
        detail=detail,
        portal_url=cfg.portal_url,
        sensitive=sensitive,
    )
    status = "cancelled" if (not link.opted_in or link.notifications_paused) else "pending"
    failure_cat = "opted_out" if status == "cancelled" else None
    row = WhatsAppNotification(
        id=str(uuid4()),
        idempotency_key=idempotency_key,
        grievance_id=grievance_id,
        draft_id=draft_id,
        recipient_id=recipient_id,
        notification_type=notification_type,
        channel="whatsapp",
        language=lang,
        template_name=template_name or f"{cfg.template_prefix}_{notification_type}",
        template_params=template_params if template_params is not None else ([reference] if reference else []),
        message_text=body,
        scheduled_at=ts if scheduled_at is None else scheduled_at,
        status=status,
        failure_category=failure_cat,
        created_at=ts,
        completed_at=ts if status == "cancelled" else None,
    )
    db.add(row)
    db.flush()
    return row


def cancel_stale_draft_reminders(db: Session, draft_id: str, now: int | None = None) -> int:
    ts = int(time.time()) if now is None else now
    res = db.execute(
        update(WhatsAppNotification)
        .where(
            WhatsAppNotification.draft_id == draft_id,
            WhatsAppNotification.status.in_(("pending", "retry_scheduled", "blocked")),
        )
        .values(status="cancelled", failure_category="superseded", completed_at=ts)
    )
    return int(res.rowcount or 0)


def scan_sla_and_reminders(
    db: Session,
    cfg: WhatsAppSettings,
    *,
    now: int | None = None,
) -> dict[str, int]:
    """Controlled-clock scanner for draft reminders, approaching SLAs, breaches, and overdue tasks."""
    ts = int(time.time()) if now is None else now
    now_dt = datetime.fromtimestamp(ts, tz=UTC)
    counts = {"draft_reminders": 0, "sla_warnings": 0, "sla_breaches": 0, "task_reminders": 0}

    # 1. Draft clarification / confirmation reminders
    convs = list(
        db.scalars(
            select(WhatsAppConversation).where(WhatsAppConversation.active_draft_id.is_not(None))
        )
    )
    for conv in convs:
        draft = db.get(GrievanceDraft, conv.active_draft_id)
        if draft is None or draft.state in ("confirmed", "abandoned"):
            cancel_stale_draft_reminders(db, conv.active_draft_id, now=ts)
            continue
        if ts - conv.updated_at < cfg.reminder_cooldown_seconds:
            continue
        sent_count = (
            db.scalar(
                select(func.count(WhatsAppNotification.id)).where(
                    WhatsAppNotification.draft_id == draft.id,
                    WhatsAppNotification.status != "cancelled",
                )
            )
            or 0
        )
        if sent_count >= cfg.reminder_max_count:
            continue
        ntype = "draft_confirmation_reminder" if conv.pending_confirmation else "missing_info_reminder"
        row = enqueue_notification(
            db,
            cfg,
            idempotency_key=f"{ntype}:{draft.id}:{sent_count + 1}",
            recipient_id=conv.owner_id,
            notification_type=ntype,
            draft_id=draft.id,
            scheduled_at=ts,
            now=ts,
        )
        if row is not None:
            counts["draft_reminders"] += 1

    # 2. SLA approaching warnings & breaches from authoritative SlaClock / SlaAdjustment
    clocks = list(db.scalars(select(SlaClock)))
    warn_horizon = cfg.sla_warning_hours * 3600
    for clock in clocks:
        case = db.get(Grievance, clock.grievance_id)
        if case is None or case.status in ("resolved", "closed"):
            continue
        adj = db.scalar(
            select(SlaAdjustment.deadline)
            .where(SlaAdjustment.grievance_id == case.id)
            .order_by(SlaAdjustment.version.desc())
            .limit(1)
        )
        deadline = adj or clock.original_deadline
        if deadline is None:
            continue
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        remaining = (deadline - now_dt).total_seconds()
        sensitive = bool(case.sensitive_snapshot or case.identity_hiding_snapshot)
        if remaining <= 0:
            # Record breach alert if absent and notify authorized owner; never auto-bypass policy
            existing_alert = db.scalar(
                select(SlaAlert.id).where(
                    SlaAlert.grievance_id == case.id,
                    SlaAlert.kind == "actual_breach",
                )
            )
            row = enqueue_notification(
                db,
                cfg,
                idempotency_key=f"sla_breach_escalation:{case.id}",
                recipient_id=case.owner_id,
                notification_type="sla_breach_escalation",
                grievance_id=case.id,
                reference=case.reference,
                detail=f"Deadline {deadline.date().isoformat()} passed.",
                sensitive=sensitive,
                now=ts,
            )
            if row is not None and existing_alert is not None:
                counts["sla_breaches"] += 1
            elif row is not None:
                db.add(
                    AuditEvent(
                        id=str(uuid4()),
                        actor_type="SYSTEM",
                        actor_id=None,
                        action="sla.breach_notified",
                        target_type="grievance",
                        target_id=case.id,
                        outcome="allowed",
                        reason="sla_breach",
                    )
                )
                counts["sla_breaches"] += 1
        elif remaining <= warn_horizon:
            row = enqueue_notification(
                db,
                cfg,
                idempotency_key=f"sla_warning:{case.id}:{deadline.date().isoformat()}",
                recipient_id=case.owner_id,
                notification_type="sla_warning",
                grievance_id=case.id,
                reference=case.reference,
                detail=f"Deadline: {deadline.date().isoformat()}.",
                sensitive=sensitive,
                now=ts,
            )
            if row is not None:
                counts["sla_warnings"] += 1

    # 3. Overdue department tasks
    tasks = list(db.scalars(select(DepartmentTask)))
    for task in tasks:
        if task.status == "completed":
            db.execute(
                update(WhatsAppNotification)
                .where(
                    WhatsAppNotification.grievance_id == task.grievance_id,
                    WhatsAppNotification.notification_type == "task_overdue_reminder",
                    WhatsAppNotification.status.in_(("pending", "retry_scheduled", "blocked")),
                )
                .values(status="cancelled", failure_category="task_completed", completed_at=ts)
            )
            continue
        deadline = task.deadline.replace(tzinfo=UTC) if task.deadline.tzinfo is None else task.deadline
        if deadline < now_dt:
            case = db.get(Grievance, task.grievance_id)
            if case:
                row = enqueue_notification(
                    db,
                    cfg,
                    idempotency_key=f"task_overdue_reminder:{task.id}:{task.version}",
                    recipient_id=case.owner_id,
                    notification_type="task_overdue_reminder",
                    grievance_id=case.id,
                    reference=case.reference,
                    sensitive=bool(case.sensitive_snapshot or case.identity_hiding_snapshot),
                    now=ts,
                )
                if row is not None:
                    counts["task_reminders"] += 1

    return counts


def _send_template(
    cfg: WhatsAppSettings, phone: str, template_name: str, language: str, params: list
) -> SendResult:
    lang_map = {"en": "en_US", "hi": "hi", "mr": "mr"}
    components = []
    if params:
        components.append(
            {
                "type": "body",
                "parameters": [{"type": "text", "text": str(p)[:200]} for p in params],
            }
        )
    try:
        resp = httpx.post(
            f"https://graph.facebook.com/{cfg.api_version}/{cfg.phone_number_id}/messages",
            headers={"Authorization": "Bearer " + cfg.access_token.get_secret_value()},
            json={
                "messaging_product": "whatsapp",
                "type": "template",
                "to": phone,
                "template": {
                    "name": template_name,
                    "language": {"code": lang_map.get(language, "en_US")},
                    "components": components,
                },
            },
            timeout=5,
            follow_redirects=False,
        )
        if resp.is_success:
            payload = resp.json()
            msgs = payload.get("messages") if isinstance(payload, dict) else None
            if isinstance(msgs, list) and msgs and isinstance(msgs[0], dict) and msgs[0].get("id"):
                return SendResult(accepted=True, retryable=False, message_id=str(msgs[0]["id"]))
            return SendResult(accepted=False, retryable=True, error="missing_message_id")
        if resp.status_code in (401, 403, 429) or resp.status_code >= 500:
            return SendResult(accepted=False, retryable=True, error=f"http_{resp.status_code}")
        return SendResult(accepted=False, retryable=False, error=f"http_{resp.status_code}")
    except (httpx.HTTPError, ValueError):
        return SendResult(accepted=False, retryable=True, error="network_error")


def process_outbox(
    db: Session,
    cfg: WhatsAppSettings,
    *,
    phone_for_recipient: Callable[[str], str | None],
    now: int | None = None,
    limit: int = 25,
) -> dict[str, int]:
    """Claim and deliver due outbox notifications with window, template, and retry enforcement."""
    ts = int(time.time()) if now is None else now
    stats = {"sent": 0, "blocked": 0, "retried": 0, "failed": 0, "cancelled": 0}
    if not cfg.notifications_enabled:
        return stats

    due_ids = list(
        db.scalars(
            select(WhatsAppNotification.id)
            .where(
                WhatsAppNotification.status.in_(("pending", "retry_scheduled")),
                WhatsAppNotification.scheduled_at <= ts,
                WhatsAppNotification.next_retry_at <= ts,
            )
            .order_by(WhatsAppNotification.scheduled_at.asc())
            .limit(limit)
        )
    )
    for nid in due_ids:
        row = db.get(WhatsAppNotification, nid, with_for_update=True)
        if row is None or row.status not in ("pending", "retry_scheduled"):
            continue
        if row.provider_message_id is not None:
            row.status = "sent"
            continue
        link = db.get(WhatsAppLink, row.recipient_id)
        if link is None or not link.opted_in or link.notifications_paused or link.expires <= ts:
            row.status = "cancelled"
            row.failure_category = "opted_out"
            row.completed_at = ts
            stats["cancelled"] += 1
            continue

        in_window = link.last_inbound_at > 0 and (ts - link.last_inbound_at) < 86400
        if not in_window and (not cfg.templates_approved or not row.template_name):
            row.status = "blocked"
            row.failure_category = "template_required_outside_window"
            stats["blocked"] += 1
            continue

        phone = phone_for_recipient(row.recipient_id)
        if not phone:
            row.status = "blocked"
            row.failure_category = "recipient_phone_unavailable"
            stats["blocked"] += 1
            continue

        row.status = "processing"
        db.flush()

        if in_window:
            result = send_text(cfg, phone, row.message_text)
        else:
            result = _send_template(cfg, phone, row.template_name, row.language, row.template_params)

        if result.accepted:
            row.provider_message_id = result.message_id
            row.status = "sent"
            row.failure_category = None
            row.completed_at = ts
            stats["sent"] += 1
            logger.info("whatsapp_notification_sent id=%s recipient=%s", row.id, mask_phone(phone))
        elif result.retryable and row.retry_count + 1 < MAX_RETRIES:
            row.retry_count += 1
            row.next_retry_at = ts + min(300, 2 ** min(row.retry_count, 8))
            row.status = "retry_scheduled"
            row.failure_category = result.error
            stats["retried"] += 1
        else:
            row.retry_count += 1
            row.status = "failed"
            row.failure_category = result.error
            row.completed_at = ts
            stats["failed"] += 1
    db.flush()
    return stats


def record_notification_status(
    db: Session, wamid: str, status: str, stamp: int, error_detail: str | None = None
) -> None:
    if status not in ("sent", "delivered", "read", "failed"):
        return
    row = db.scalar(
        select(WhatsAppNotification)
        .where(WhatsAppNotification.provider_message_id == wamid)
        .with_for_update()
    )
    if row is None:
        return
    if DELIVERY_RANK.get(status, -1) <= DELIVERY_RANK.get(row.status, -1):
        return
    row.status = status
    if status in ("delivered", "read", "failed"):
        row.completed_at = stamp
    if status == "failed" and error_detail:
        row.failure_category = error_detail[:64]
