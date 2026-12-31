"""Acceptance tests for Feature 8: Autonomous WhatsApp notifications, SLA reminders & escalations."""

import time
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_whatsapp_cloud import PHONE, inbound, pair, status_event
from test_whatsapp_cloud import cloud as cloud

from app.core.whatsapp import WhatsAppSettings
from app.models import Department, Grievance, Role, User, UserRole
from app.models.department_task import DepartmentTask
from app.models.sla import SlaClock
from app.models.whatsapp import WhatsAppLink, WhatsAppNotification
from app.services.whatsapp_notifications import (
    enqueue_notification,
    process_outbox,
    scan_sla_and_reminders,
)


def _notif_cfg(*, templates_approved: bool = False) -> WhatsAppSettings:
    return WhatsAppSettings(
        _env_file=None,
        enabled=True,
        access_token="test-token",
        app_secret="app-secret",
        verify_token="verify",
        business_number="919000000002",
        phone_number_id="123",
        business_account_id="456",
        api_version="v23.0",
        portal_url="https://portal.example",
        notifications_enabled=True,
        templates_approved=templates_approved,
        reminder_cooldown_seconds=3600,
        reminder_max_count=2,
        sla_warning_hours=24,
    )


def test_registration_ack_window_templates_callbacks_and_opt_out(cloud, monkeypatch, auth_context):
    client, out = cloud
    owner = citizen(client, "wa-f8-u1")
    assert inbound(client, "f8-p1", pair(client, owner)).status_code == 200

    # Register a grievance via WhatsApp -> enqueues exactly one registration_ack
    assert (
        inbound(client, "f8-g1", "Water leak. Locality: Camp, Taluka: Haveli, 2026-12-29").status_code
        == 200
    )
    assert inbound(client, "f8-g2", "CONFIRM").status_code == 200
    grievances = client.get("/api/v1/grievances", headers=owner).json()
    assert len(grievances) == 1
    gid = grievances[0]["id"]

    cfg = _notif_cfg(templates_approved=False)
    now = int(time.time())
    with Session(auth_context[1]) as db, db.begin():
        uid = db.get(Grievance, gid).owner_id
        # Duplicate enqueue with same idempotency_key does not duplicate
        enqueue_notification(
            db,
            cfg,
            idempotency_key=f"registration_ack:{gid}",
            recipient_id=uid,
            notification_type="registration_ack",
            grievance_id=gid,
            reference=grievances[0]["reference"],
            now=now,
        )
        notifs = list(db.scalars(select(WhatsAppNotification)))
        assert len(notifs) == 1 and notifs[0].status == "pending"

        # Inside 24h window -> delivers via send_text and marks status="sent" (NOT delivered!)
        stats = process_outbox(db, cfg, phone_for_recipient=lambda _: PHONE, now=now)
        assert stats["sent"] == 1
        db.refresh(notifs[0])
        assert notifs[0].status == "sent" and notifs[0].provider_message_id is not None
        wamid = notifs[0].provider_message_id

    # Meta delivery callback updates notification to delivered -> read
    assert status_event(client, wamid, "delivered").status_code == 200
    assert status_event(client, wamid, "read").status_code == 200
    history = client.get("/api/v1/whatsapp/notifications", headers=owner).json()
    assert history[0]["status"] == "read"

    # Outside 24h window without approved templates -> blocked
    future = now + 90000
    with Session(auth_context[1]) as db, db.begin():
        enqueue_notification(
            db,
            cfg,
            idempotency_key=f"dept:{gid}",
            recipient_id=uid,
            notification_type="department_assigned",
            grievance_id=gid,
            reference=grievances[0]["reference"],
            now=future,
        )
        stats_blocked = process_outbox(db, cfg, phone_for_recipient=lambda _: PHONE, now=future)
        assert stats_blocked["blocked"] == 1

    # Citizen opts out via preferences -> future notifications cancelled
    pref = client.put(
        "/api/v1/whatsapp/preferences",
        headers=owner,
        json={"notifications_paused": True},
    )
    assert pref.status_code == 200 and pref.json()["notifications_paused"] is True
    with Session(auth_context[1]) as db, db.begin():
        row = enqueue_notification(
            db,
            cfg,
            idempotency_key=f"optout:{gid}",
            recipient_id=uid,
            notification_type="resolution",
            grievance_id=gid,
            reference=grievances[0]["reference"],
            now=future,
        )
        assert row is not None and row.status == "cancelled"


def test_sla_reminders_breach_escalation_retry_and_admin_endpoints(cloud, monkeypatch, auth_context):
    client, out = cloud
    owner = citizen(client, "wa-f8-u2")
    assert inbound(client, "f8-p2", pair(client, owner)).status_code == 200

    # Start an incomplete draft -> triggers missing_info_reminder after cooldown on controlled clock
    assert inbound(client, "f8-d1", "Broken drain cover").status_code == 200
    cfg = _notif_cfg(templates_approved=True)
    base_now = int(time.time())
    with Session(auth_context[1]) as db, db.begin():
        counts = scan_sla_and_reminders(db, cfg, now=base_now + 4000)
        assert counts["draft_reminders"] == 1

    # Confirm draft -> stale pending reminder is cancelled
    assert (
        inbound(client, "f8-d2", "Locality: Camp, Taluka: Haveli, 2026-12-29").status_code == 200
    )
    assert inbound(client, "f8-d3", "CONFIRM").status_code == 200
    grievances = client.get("/api/v1/grievances", headers=owner).json()
    gid = grievances[0]["id"]

    # Seed SlaClock (approaching -> warning, then breached -> escalation) and overdue DepartmentTask
    with Session(auth_context[1]) as db, db.begin():
        uid = db.get(Grievance, gid).owner_id
        dep = Department(id="dep-f8-1", external_id="DEP-F8", name="Drainage")
        db.add(dep)
        db.flush()
        db.add(
            SlaClock(
                grievance_id=gid,
                policy={"days": 3},
                registration=datetime.fromtimestamp(base_now, tz=UTC),
                original_deadline=datetime.fromtimestamp(base_now + 10 * 3600, tz=UTC),
            )
        )
        db.add(
            DepartmentTask(
                id="task-f8-1",
                grievance_id=gid,
                department_id=dep.id,
                owner_id=uid,
                kind="repair",
                deadline=datetime.fromtimestamp(base_now + 5 * 3600, tz=UTC),
                status="pending",
                dependencies=[],
                version=1,
            )
        )
        warn_counts = scan_sla_and_reminders(db, cfg, now=base_now + 100)
        assert warn_counts["sla_warnings"] == 1
        breach_counts = scan_sla_and_reminders(db, cfg, now=base_now + 12 * 3600)
        assert breach_counts["sla_breaches"] == 1 and breach_counts["task_reminders"] == 1

        # Simulate transient 503 failure -> retry_scheduled, then permanent 400 -> failed
        link = db.get(WhatsAppLink, uid)
        link.last_inbound_at = base_now + 12 * 3600
        with monkeypatch.context() as m:
            m.setattr(httpx, "post", lambda *a, **kw: httpx.Response(503))
            st_retry = process_outbox(db, cfg, phone_for_recipient=lambda _: PHONE, now=base_now + 12 * 3600)
            assert st_retry["retried"] >= 1
        with monkeypatch.context() as m:
            m.setattr(httpx, "post", lambda *a, **kw: httpx.Response(400))
            st_fail = process_outbox(db, cfg, phone_for_recipient=lambda _: PHONE, now=base_now + 12 * 3600 + 600)
            assert st_fail["failed"] >= 1

    # Citizen cannot access admin notifications; authorized officer can inspect and retry
    assert client.get("/api/v1/whatsapp/admin/notifications", headers=owner).status_code == 404
    officer_headers = citizen(client, "wa-f8-officer")
    with Session(auth_context[1]) as db, db.begin():
        off_user = db.scalar(select(User).where(User.email == "wa-f8-officer@example.com"))
        off_role = db.scalar(select(Role).where(Role.code == "officer"))
        db.add(
            UserRole(
                user_id=off_user.id,
                role_id=off_role.id,
                scope_type="department",
                department_id="dep-f8-1",
            )
        )
    admin_list = client.get("/api/v1/whatsapp/admin/notifications", headers=officer_headers)
    assert admin_list.status_code == 200
    failed_item = next(x for x in admin_list.json() if x["status"] == "failed")
    retry_resp = client.post(
        f"/api/v1/whatsapp/admin/notifications/{failed_item['id']}/retry",
        headers=officer_headers,
    )
    assert retry_resp.status_code == 200 and retry_resp.json()["status"] == "pending"
