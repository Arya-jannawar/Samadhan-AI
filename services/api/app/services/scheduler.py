"""Persistent, idempotent background scheduler for SLA, WhatsApp, and Gmail workers."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.gmail import GmailSettings
from app.core.whatsapp import WhatsAppSettings
from app.db.session import SessionLocal
from app.models.integrations import IntegrationHealthRecord
from app.models.whatsapp import WhatsAppLink, WhatsAppNotification
from app.services.gmail import poll_mailbox, process_email_outbox
from app.services.whatsapp_notifications import process_outbox, scan_sla_and_reminders

logger = logging.getLogger("app.scheduler")


def _record_heartbeat(
    db: Session,
    *,
    status: str,
    now: int,
    details: dict[str, Any],
    error_category: str | None = None,
) -> None:
    rec = db.get(IntegrationHealthRecord, "background_workers")
    if rec is None:
        rec = IntegrationHealthRecord(integration="background_workers")
        db.add(rec)
    rec.status = status
    rec.configured = True
    rec.updated_at = now
    if status == "healthy":
        rec.last_success_at = now
        rec.error_category = None
        rec.recovery_status = "none"
    else:
        rec.last_failure_at = now
        rec.error_category = error_category
        rec.recovery_status = "retry_scheduled"
    rec.details = details


def run_scheduler_tick(
    db: Session,
    *,
    cloud: WhatsAppSettings | None = None,
    gmail: GmailSettings | None = None,
    now: int | None = None,
) -> dict[str, Any]:
    """Run one idempotent maintenance tick across SLA, WhatsApp, and Gmail outboxes."""
    ts = int(now if now is not None else time.time())
    summary: dict[str, Any] = {"tick_at": ts, "recovered_stalled": 0, "whatsapp": None, "gmail": None}

    try:
        # 1. Recover any stalled "processing" notifications older than 5 minutes
        stalled = list(
            db.scalars(
                select(WhatsAppNotification).where(
                    WhatsAppNotification.status == "processing",
                    WhatsAppNotification.created_at <= ts - 300,
                )
            ).all()
        )
        for job in stalled:
            job.status = "retry_scheduled"
            job.failure_category = job.failure_category or "worker_restart_recovery"
            job.next_retry_at = ts
            summary["recovered_stalled"] += 1

        # 2. WhatsApp SLA scan & outbox delivery
        if cloud and cloud.enabled and cloud.notifications_enabled:
            sla_stats = scan_sla_and_reminders(db, cloud, now=ts)

            def _phone_for(user_id: str) -> str | None:
                link = db.scalar(
                    select(WhatsAppLink).where(
                        WhatsAppLink.user_id == user_id,
                        WhatsAppLink.is_active.is_(True),
                    )
                )
                return link.phone_e164 if link else None

            outbox_stats = process_outbox(db, cloud, phone_for_recipient=_phone_for, now=ts)
            summary["whatsapp"] = {"sla": sla_stats, "outbox": outbox_stats}

        # 3. Gmail polling & outbox delivery (isolated from WhatsApp failures)
        if gmail and gmail.enabled:
            try:
                polled = poll_mailbox(db, gmail)
                emailed = process_email_outbox(db, gmail, now=ts)
                summary["gmail"] = {"poll": polled, "outbox": emailed}
            except Exception as exc:
                logger.warning("scheduler_gmail_error", extra={"error": type(exc).__name__})
                summary["gmail"] = {"error": type(exc).__name__}

        _record_heartbeat(db, status="healthy", now=ts, details=summary)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("scheduler_tick_failed")
        try:
            _record_heartbeat(
                db,
                status="degraded",
                now=ts,
                details={"tick_at": ts},
                error_category=type(exc).__name__,
            )
            db.commit()
        except Exception:
            db.rollback()
    return summary


async def scheduler_loop(
    stop_event: asyncio.Event,
    *,
    cloud: WhatsAppSettings | None,
    gmail: GmailSettings | None,
    interval_seconds: int = 60,
) -> None:
    """Run periodic scheduler ticks until stop_event is set, preventing overlapping runs."""
    lock = asyncio.Lock()
    while not stop_event.is_set():
        if not lock.locked():
            async with lock:
                with SessionLocal() as db:
                    run_scheduler_tick(db, cloud=cloud, gmail=gmail)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue
