"""Integration health diagnostics, deduplicated alerts, failed job management, and safe recovery."""

import os
import shutil
import time
from uuid import uuid4

import httpx
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.email import normalize_email
from app.core.errors import DomainError
from app.core.gmail import GmailSettings
from app.core.whatsapp import WhatsAppSettings
from app.models import (
    Category,
    Department,
    DraftAttachment,
    Grievance,
    ImportRun,
)
from app.models.gmail import GmailConnection, GmailProcessedMessage
from app.models.integrations import IntegrationAlert, IntegrationHealthRecord
from app.models.sla import SlaAlert, SlaClock
from app.models.whatsapp import (
    WhatsAppEvidence,
    WhatsAppLink,
    WhatsAppNotification,
    WhatsAppReceipt,
)
from app.services.audit import AuditInput, append_audit
from app.services.gmail import ensure_access_token
from app.services.grievance_draft import inaccessible
from app.services.review_source import APPROVED_HASHES

STALLED_JOB_SECONDS = 120


def _upsert_health(
    db: Session,
    integration: str,
    *,
    status: str,
    configured: bool,
    latency_ms: int | None = None,
    error_category: str | None = None,
    recovery_status: str = "none",
    details: dict | None = None,
    now: int,
) -> IntegrationHealthRecord:
    rec = db.get(IntegrationHealthRecord, integration)
    if rec is None:
        rec = IntegrationHealthRecord(integration=integration)
        db.add(rec)
    rec.status = status
    rec.configured = configured
    rec.latency_ms = latency_ms
    if status == "healthy":
        rec.last_success_at = now
        rec.error_category = None
    elif status in ("degraded", "rate_limited", "auth_expired", "temporarily_unavailable", "disconnected"):
        rec.last_failure_at = now
        rec.error_category = error_category
    rec.recovery_status = recovery_status
    rec.details = details or {}
    rec.updated_at = now
    return rec


def _upsert_alert(
    db: Session, dedup_key: str, integration: str, severity: str, message: str, now: int
) -> IntegrationAlert:
    alert = db.scalar(select(IntegrationAlert).where(IntegrationAlert.dedup_key == dedup_key))
    if alert is None:
        alert = IntegrationAlert(
            id=str(uuid4()),
            dedup_key=dedup_key,
            integration=integration,
            severity=severity,
            message=message[:255],
            created_at=now,
            updated_at=now,
        )
        db.add(alert)
    else:
        alert.severity = severity
        alert.message = message[:255]
        alert.resolved_at = None
        alert.updated_at = now
    return alert


def _resolve_alert(db: Session, dedup_key: str, now: int) -> None:
    alert = db.scalar(
        select(IntegrationAlert).where(
            IntegrationAlert.dedup_key == dedup_key, IntegrationAlert.resolved_at.is_(None)
        )
    )
    if alert is not None:
        alert.resolved_at = now
        alert.updated_at = now


def collect_dashboard(db: Session, *, now: int | None = None) -> dict:
    ts = int(time.time()) if now is None else now
    cards: list[dict] = []

    # 1. Database
    t0 = time.monotonic()
    try:
        db.execute(text("SELECT 1"))
        fk_on = True
        if db.get_bind().dialect.name == "sqlite":
            fk_on = bool(db.execute(text("PRAGMA foreign_keys")).scalar())
        lat = int((time.monotonic() - t0) * 1000)
        db_status = "healthy" if fk_on else "degraded"
        rec = _upsert_health(
            db,
            "database",
            status=db_status,
            configured=True,
            latency_ms=lat,
            error_category=None if fk_on else "foreign_keys_disabled",
            details={"dialect": db.get_bind().dialect.name, "foreign_keys": fk_on},
            now=ts,
        )
        if db_status == "healthy":
            _resolve_alert(db, "db:readiness", ts)
    except Exception:
        rec = _upsert_health(
            db,
            "database",
            status="temporarily_unavailable",
            configured=True,
            error_category="db_connectivity_error",
            now=ts,
        )
        _upsert_alert(db, "db:readiness", "database", "critical", "Database readiness check failed", ts)
    cards.append(_card_dict("Database", rec))

    # 2. Attachment Storage
    att_count = (db.scalar(select(func.count(DraftAttachment.draft_id))) or 0) + (
        db.scalar(select(func.count(WhatsAppEvidence.id))) or 0
    )
    free_mb = int(shutil.disk_usage(".").free / (1024 * 1024))
    st_status = "healthy" if free_mb > 50 else "degraded"
    rec = _upsert_health(
        db,
        "attachment_storage",
        status=st_status,
        configured=True,
        details={"stored_evidence_items": att_count, "free_disk_mb": free_mb},
        now=ts,
    )
    cards.append(_card_dict("Attachment Storage", rec))

    # 3. WhatsApp Cloud API (never "healthy" solely from key presence; uses actual receipts/notifs)
    wa_cfg = WhatsAppSettings()
    wa_links = db.scalar(select(func.count(WhatsAppLink.owner_id))) or 0
    wa_failed = (
        db.scalar(
            select(func.count(WhatsAppNotification.id)).where(
                WhatsAppNotification.channel == "whatsapp",
                WhatsAppNotification.status == "failed",
            )
        )
        or 0
    )
    last_wa_ok = db.scalar(
        select(func.max(WhatsAppReceipt.status_updated_at)).where(
            WhatsAppReceipt.status.in_(("accepted_by_provider", "sent", "delivered", "read"))
        )
    )
    if not wa_cfg.enabled:
        wa_status = "not_configured"
    elif wa_failed > 5:
        wa_status = "degraded"
        _upsert_alert(db, "wa:failures", "whatsapp", "warning", f"{wa_failed} failed WhatsApp notifications", ts)
    elif last_wa_ok:
        wa_status = "healthy"
        _resolve_alert(db, "wa:failures", ts)
    else:
        wa_status = "unknown"
    existing_wa = db.get(IntegrationHealthRecord, "whatsapp")
    if existing_wa and existing_wa.status in ("auth_expired", "rate_limited", "temporarily_unavailable"):
        wa_status = existing_wa.status
    rec = _upsert_health(
        db,
        "whatsapp",
        status=wa_status,
        configured=wa_cfg.enabled,
        error_category=existing_wa.error_category if existing_wa else None,
        details={"linked_citizens": wa_links, "failed_notifications": wa_failed, "last_ok": last_wa_ok},
        now=ts,
    )
    cards.append(_card_dict("WhatsApp Cloud API", rec))

    # 4. Gmail API
    gm_cfg = GmailSettings()
    gm_conn = (
        db.get(GmailConnection, normalize_email(gm_cfg.mailbox))
        if gm_cfg.enabled and gm_cfg.mailbox
        else db.scalar(select(GmailConnection).limit(1))
    )
    gm_processed = db.scalar(select(func.count(GmailProcessedMessage.message_id))) or 0
    if not gm_cfg.enabled and gm_conn is None:
        gm_status = "not_configured"
    elif gm_conn is None or gm_conn.status == "disconnected":
        gm_status = "disconnected"
    elif gm_conn.status == "revoked":
        gm_status = "auth_expired"
        _upsert_alert(db, "gmail:revoked", "gmail", "critical", "Gmail OAuth authorization expired or revoked", ts)
    else:
        gm_status = "healthy"
        _resolve_alert(db, "gmail:revoked", ts)
    rec = _upsert_health(
        db,
        "gmail",
        status=gm_status,
        configured=bool(gm_cfg.enabled or gm_conn is not None),
        details={
            "mailbox": gm_conn.mailbox if gm_conn else None,
            "has_refresh_token": bool(gm_conn and gm_conn.refresh_token),
            "processed_emails": gm_processed,
        },
        now=ts,
    )
    cards.append(_card_dict("Gmail API", rec))

    # 5. Groq LLM & Speech-to-Text & Gemini
    groq_set = bool(os.environ.get("GROQ_API_KEY", "").strip())
    gemini_set = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    for key, label, is_set in (
        ("groq_llm", "Groq LLM", groq_set),
        ("gemini_llm", "Gemini LLM", gemini_set),
        ("speech_to_text", "Speech-to-Text (Whisper)", groq_set),
    ):
        prev = db.get(IntegrationHealthRecord, key)
        st = (
            prev.status
            if prev and prev.status in ("healthy", "rate_limited", "degraded", "temporarily_unavailable")
            else ("unknown" if is_set else "not_configured")
        )
        rec = _upsert_health(db, key, status=st, configured=is_set, now=ts)
        cards.append(_card_dict(label, rec))

    # 6. RAG, Embedding Model, Vector Index
    cat_count = db.scalar(select(func.count(Category.id))) or 0
    dept_count = db.scalar(select(func.count(Department.id))) or 0
    cat_import = db.scalar(
        select(ImportRun)
        .where(ImportRun.dataset_name == "grievance_category_master", ImportRun.status == "completed")
        .order_by(ImportRun.id.desc())
        .limit(1)
    )
    checksum_ok = bool(
        cat_import and cat_import.checksum == APPROVED_HASHES.get("grievance_category_master")
    )
    rag_status = "healthy" if (cat_count > 0 and dept_count > 0 and checksum_ok) else ("degraded" if cat_count > 0 else "not_configured")
    if cat_count > 0 and not checksum_ok:
        _upsert_alert(db, "rag:checksum", "rag_pipeline", "warning", "Category Master checksum mismatch or unverified", ts)
    elif checksum_ok:
        _resolve_alert(db, "rag:checksum", ts)
    for key, label in (
        ("embedding_model", "Embedding Model"),
        ("vector_index", "Vector Index"),
        ("rag_pipeline", "RAG Pipeline"),
    ):
        rec = _upsert_health(
            db,
            key,
            status=rag_status,
            configured=cat_count > 0,
            details={"categories": cat_count, "departments": dept_count, "checksum_verified": checksum_ok},
            now=ts,
        )
        cards.append(_card_dict(label, rec))

    # 7. LangGraph Workflow & Langfuse
    case_count = db.scalar(select(func.count(Grievance.id))) or 0
    rec = _upsert_health(
        db,
        "langgraph_workflow",
        status="healthy" if case_count >= 0 else "unknown",
        configured=True,
        details={"registered_grievances": case_count},
        now=ts,
    )
    cards.append(_card_dict("LangGraph Workflow", rec))

    lf_set = bool(
        os.environ.get("LANGFUSE_PUBLIC_KEY", "").strip()
        and os.environ.get("LANGFUSE_SECRET_KEY", "").strip()
    )
    rec = _upsert_health(
        db,
        "langfuse",
        status="unknown" if lf_set else "not_configured",
        configured=lf_set,
        now=ts,
    )
    cards.append(_card_dict("Langfuse Observability", rec))

    # 8. Background Workers, Notification Scheduler, SLA Engine
    pending_notifs = (
        db.scalar(
            select(func.count(WhatsAppNotification.id)).where(
                WhatsAppNotification.status.in_(("pending", "retry_scheduled"))
            )
        )
        or 0
    )
    stalled = (
        db.scalar(
            select(func.count(WhatsAppNotification.id)).where(
                WhatsAppNotification.status == "processing",
                WhatsAppNotification.created_at < ts - STALLED_JOB_SECONDS,
            )
        )
        or 0
    )
    w_status = "degraded" if stalled > 0 else "healthy"
    if stalled > 0:
        _upsert_alert(db, "workers:stalled", "background_workers", "warning", f"{stalled} stalled processing jobs detected", ts)
    else:
        _resolve_alert(db, "workers:stalled", ts)
    for key, label in (
        ("background_workers", "Background Workers"),
        ("notification_scheduler", "Notification Scheduler"),
    ):
        rec = _upsert_health(
            db,
            key,
            status=w_status,
            configured=True,
            details={"pending_jobs": pending_notifs, "stalled_jobs": stalled},
            now=ts,
        )
        cards.append(_card_dict(label, rec))

    sla_clocks = db.scalar(select(func.count(SlaClock.grievance_id))) or 0
    sla_alerts = db.scalar(select(func.count(SlaAlert.id))) or 0
    rec = _upsert_health(
        db,
        "sla_engine",
        status="healthy",
        configured=True,
        details={"active_clocks": sla_clocks, "alerts": sla_alerts},
        now=ts,
    )
    cards.append(_card_dict("SLA Monitoring Engine", rec))

    alerts = list(
        db.scalars(
            select(IntegrationAlert)
            .order_by(IntegrationAlert.resolved_at.is_(None).desc(), IntegrationAlert.updated_at.desc())
            .limit(30)
        )
    )
    failed_jobs = list_failed_jobs(db)
    notif_stats = {
        st_name: (
            db.scalar(
                select(func.count(WhatsAppNotification.id)).where(
                    WhatsAppNotification.status == st_name
                )
            )
            or 0
        )
        for st_name in ("pending", "sent", "delivered", "read", "failed", "blocked", "retry_scheduled")
    }
    overall = (
        "critical"
        if any(c["status"] in ("temporarily_unavailable", "auth_expired") for c in cards)
        else "degraded"
        if any(c["status"] in ("degraded", "rate_limited", "disconnected") for c in cards)
        else "healthy"
    )
    db.flush()
    return {
        "overall_status": overall,
        "updated_at": ts,
        "integrations": cards,
        "alerts": [
            {
                "id": a.id,
                "integration": a.integration,
                "severity": a.severity,
                "message": a.message,
                "resolved_at": a.resolved_at,
                "created_at": a.created_at,
            }
            for a in alerts
        ],
        "failed_jobs": failed_jobs,
        "notification_stats": notif_stats,
    }


def _card_dict(name: str, rec: IntegrationHealthRecord) -> dict:
    return {
        "key": rec.integration,
        "name": name,
        "status": rec.status,
        "configured": rec.configured,
        "latency_ms": rec.latency_ms,
        "last_success_at": rec.last_success_at,
        "last_failure_at": rec.last_failure_at,
        "error_category": rec.error_category,
        "recovery_status": rec.recovery_status,
        "details": rec.details,
    }


def probe_integration(db: Session, actor_id: str, integration: str) -> dict:
    ts = int(time.time())
    t0 = time.monotonic()
    if integration == "whatsapp":
        cfg = WhatsAppSettings()
        if not cfg.enabled:
            rec = _upsert_health(db, "whatsapp", status="not_configured", configured=False, now=ts)
        else:
            try:
                r = httpx.get(
                    f"https://graph.facebook.com/{cfg.api_version}/{cfg.phone_number_id}",
                    headers={"Authorization": "Bearer " + cfg.access_token.get_secret_value()},
                    timeout=5,
                    follow_redirects=False,
                )
                lat = int((time.monotonic() - t0) * 1000)
                if r.is_success:
                    rec = _upsert_health(db, "whatsapp", status="healthy", configured=True, latency_ms=lat, now=ts)
                elif r.status_code in (401, 403):
                    rec = _upsert_health(db, "whatsapp", status="auth_expired", configured=True, latency_ms=lat, error_category=f"http_{r.status_code}", now=ts)
                elif r.status_code == 429:
                    rec = _upsert_health(db, "whatsapp", status="rate_limited", configured=True, latency_ms=lat, error_category="rate_limited", now=ts)
                else:
                    rec = _upsert_health(db, "whatsapp", status="temporarily_unavailable", configured=True, latency_ms=lat, error_category=f"http_{r.status_code}", now=ts)
            except httpx.HTTPError:
                rec = _upsert_health(db, "whatsapp", status="temporarily_unavailable", configured=True, error_category="network_error", now=ts)
    elif integration == "gmail":
        cfg = GmailSettings()
        conn = db.get(GmailConnection, normalize_email(cfg.mailbox)) if cfg.mailbox else None
        if not cfg.enabled or conn is None:
            rec = _upsert_health(db, "gmail", status="not_configured" if not cfg.enabled else "disconnected", configured=cfg.enabled, now=ts)
        else:
            try:
                ensure_access_token(db, cfg, conn)
                rec = _upsert_health(db, "gmail", status="healthy", configured=True, latency_ms=int((time.monotonic() - t0) * 1000), now=ts)
            except DomainError as exc:
                st = "auth_expired" if exc.status_code == 401 else "temporarily_unavailable"
                rec = _upsert_health(db, "gmail", status=st, configured=True, error_category=exc.code, now=ts)
    else:
        dash = collect_dashboard(db, now=ts)
        match = next((c for c in dash["integrations"] if c["key"] == integration), None)
        if match is None:
            raise inaccessible()
        append_audit(
            db,
            AuditInput("HUMAN", actor_id, "integration.probe", "system", "unresolved", "allowed", "probed"),
        )
        db.commit()
        return match

    append_audit(
        db,
        AuditInput("HUMAN", actor_id, "integration.probe", "system", "unresolved", "allowed", "probed"),
    )
    db.commit()
    return _card_dict(integration, rec)


def list_failed_jobs(db: Session) -> list[dict]:
    rows = list(
        db.scalars(
            select(WhatsAppNotification)
            .where(WhatsAppNotification.status.in_(("failed", "blocked", "retry_scheduled")))
            .order_by(WhatsAppNotification.created_at.desc())
            .limit(50)
        )
    )
    return [
        {
            "id": r.id,
            "integration": r.channel,
            "job_type": r.notification_type,
            "grievance_id": r.grievance_id,
            "failure_category": r.failure_category,
            "retry_count": r.retry_count,
            "next_retry_at": r.next_retry_at,
            "eligible_for_retry": r.provider_message_id is None and r.status in ("failed", "blocked"),
            "status": r.status,
            "created_at": r.created_at,
        }
        for r in rows
    ]


def retry_failed_job(db: Session, actor_id: str, job_id: str) -> dict:
    row = db.get(WhatsAppNotification, job_id, with_for_update=True)
    if row is None:
        raise inaccessible()
    if row.provider_message_id is not None or row.status not in ("failed", "blocked"):
        raise DomainError("job_not_retryable", "Job is not eligible for retry", 409)
    row.status = "pending"
    row.next_retry_at = 0
    row.failure_category = None
    append_audit(
        db,
        AuditInput("HUMAN", actor_id, "integration.job_retry", "system", job_id, "allowed", "retried"),
    )
    db.commit()
    return {"id": row.id, "status": row.status}


def cancel_failed_job(db: Session, actor_id: str, job_id: str) -> dict:
    row = db.get(WhatsAppNotification, job_id, with_for_update=True)
    if row is None:
        raise inaccessible()
    if row.status in ("sent", "delivered", "read", "cancelled"):
        raise DomainError("job_finalized", "Job is already finalized", 409)
    row.status = "cancelled"
    row.completed_at = int(time.time())
    append_audit(
        db,
        AuditInput("HUMAN", actor_id, "integration.job_cancel", "system", job_id, "allowed", "cancelled"),
    )
    db.commit()
    return {"id": row.id, "status": row.status}


def recover_abandoned_jobs(db: Session, actor_id: str, *, now: int | None = None) -> dict:
    ts = int(time.time()) if now is None else now
    stalled = list(
        db.scalars(
            select(WhatsAppNotification).where(
                WhatsAppNotification.status == "processing",
                WhatsAppNotification.created_at < ts - STALLED_JOB_SECONDS,
            )
        )
    )
    recovered = 0
    for row in stalled:
        if row.provider_message_id is None:
            row.status = "retry_scheduled"
            row.next_retry_at = ts
            recovered += 1
    append_audit(
        db,
        AuditInput("HUMAN", actor_id, "integration.recover", "system", "unresolved", "allowed", "recovered"),
    )
    db.commit()
    return {"recovered_jobs": recovered}
