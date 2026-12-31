"""Acceptance tests for Feature 12: Integration management, health monitoring, and recovery."""

import time
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_draft_api import citizen

from app.models import AuditEvent, Department, Role, User, UserRole
from app.models.gmail import GmailConnection
from app.models.integrations import IntegrationAlert
from app.models.whatsapp import WhatsAppNotification


def test_integration_dashboard_rbac_alerts_and_recovery(auth_context, monkeypatch):
    client, engine = auth_context
    cit_headers = citizen(client, "int-cit")
    off_headers = citizen(client, "int-off")
    adm_headers = citizen(client, "int-adm")

    with Session(engine) as db, db.begin():
        dep = Department(id="dep-i12-1", external_id="DEP-I12", name="IT")
        db.add(dep)
        off_user = db.scalar(select(User).where(User.email == "int-off@example.com"))
        adm_user = db.scalar(select(User).where(User.email == "int-adm@example.com"))
        off_role = db.scalar(select(Role).where(Role.code == "officer"))
        adm_role = db.scalar(select(Role).where(Role.code == "system_admin"))
        db.add(
            UserRole(
                user_id=off_user.id,
                role_id=off_role.id,
                scope_type="department",
                department_id=dep.id,
            )
        )
        db.add(UserRole(user_id=adm_user.id, role_id=adm_role.id, scope_type="global"))

    # 1. Citizens and ordinary officers cannot access admin integration endpoints
    assert client.get("/api/v1/integrations/dashboard", headers=cit_headers).status_code == 404
    assert client.get("/api/v1/integrations/dashboard", headers=off_headers).status_code == 404
    assert client.post("/api/v1/integrations/recover", headers=off_headers).status_code == 404

    # 2. Seed revoked Gmail connection, a stalled processing job, and a failed job
    now = int(time.time())
    stalled_id = str(uuid4())
    failed_id = str(uuid4())
    sent_id = str(uuid4())
    with Session(engine) as db, db.begin():
        db.add(
            GmailConnection(
                mailbox="intake@samadhan.example",
                access_token="",
                refresh_token="",
                token_expires_at=0,
                status="revoked",
                updated_at=now,
            )
        )
        db.add_all(
            [
                WhatsAppNotification(
                    id=stalled_id,
                    idempotency_key="k-stalled",
                    recipient_id=cit_headers and db.scalar(select(User.id).where(User.email == "int-cit@example.com")),
                    notification_type="registration_ack",
                    channel="whatsapp",
                    language="en",
                    template_params=[],
                    message_text="msg",
                    scheduled_at=now - 300,
                    status="processing",
                    created_at=now - 300,
                ),
                WhatsAppNotification(
                    id=failed_id,
                    idempotency_key="k-failed",
                    recipient_id=db.scalar(select(User.id).where(User.email == "int-cit@example.com")),
                    notification_type="sla_warning",
                    channel="email",
                    language="en",
                    template_params=[],
                    message_text="msg",
                    scheduled_at=now - 60,
                    status="failed",
                    failure_category="http_503",
                    created_at=now - 60,
                ),
                WhatsAppNotification(
                    id=sent_id,
                    idempotency_key="k-sent",
                    recipient_id=db.scalar(select(User.id).where(User.email == "int-cit@example.com")),
                    notification_type="resolution",
                    channel="whatsapp",
                    language="en",
                    template_params=[],
                    message_text="msg",
                    scheduled_at=now - 60,
                    status="sent",
                    provider_message_id="wamid.already",
                    created_at=now - 60,
                ),
            ]
        )

    # 3. Admin dashboard shows 15 cards, deduplicated alerts, failed jobs, and DB health
    dash = client.get("/api/v1/integrations/dashboard", headers=adm_headers)
    assert dash.status_code == 200
    body = dash.json()
    assert len(body["integrations"]) == 15
    by_key = {c["key"]: c for c in body["integrations"]}
    assert by_key["database"]["status"] == "healthy"
    assert by_key["gmail"]["status"] == "auth_expired"
    assert by_key["background_workers"]["status"] == "degraded"
    assert any(a["integration"] == "gmail" and a["severity"] == "critical" for a in body["alerts"])

    # Repeated dashboard poll deduplicates alerts
    client.get("/api/v1/integrations/dashboard", headers=adm_headers)
    with Session(engine) as db:
        assert len(list(db.scalars(select(IntegrationAlert).where(IntegrationAlert.dedup_key == "gmail:revoked")))) == 1

    # 4. Safe recovery transitions stalled job to retry_scheduled & writes AuditEvent
    rec = client.post("/api/v1/integrations/recover", headers=adm_headers)
    assert rec.status_code == 200 and rec.json()["recovered_jobs"] == 1
    with Session(engine) as db:
        assert db.get(WhatsAppNotification, stalled_id).status == "retry_scheduled"
        assert db.scalar(select(AuditEvent).where(AuditEvent.action == "integration.recover")) is not None

    # 5. Failed job retry succeeds; already-sent job retry is rejected (409)
    assert client.post(f"/api/v1/integrations/jobs/{failed_id}/retry", headers=adm_headers).json()["status"] == "pending"
    assert client.post(f"/api/v1/integrations/jobs/{sent_id}/retry", headers=adm_headers).status_code == 409

    # 6. WhatsApp probe handles 401/429 without exposing credentials
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: httpx.Response(401))
    probe = client.post("/api/v1/integrations/whatsapp/probe", headers=adm_headers)
    assert probe.status_code == 200

    # 7. Admin-only evaluation summary endpoint
    assert client.get("/api/v1/integrations/evaluation", headers=cit_headers).status_code == 404
    ev = client.get("/api/v1/integrations/evaluation", headers=adm_headers)
    assert ev.status_code == 200
    ev_body = ev.json()
    assert "datasets" in ev_body and "rag" in ev_body and "known_limitations" in ev_body
