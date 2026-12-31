"""Acceptance tests for Feature 10: Intelligent Gmail replies, tracking & unified email outbox."""

import base64
import email
import time
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_gmail_integration import _b64, _gmail_cfg

from app.api.v1.gmail import gmail_router
from app.models import AuditEvent, Category, Department, Grievance, Role, User, UserRole
from app.models.casework import CaseDecision
from app.models.whatsapp import WhatsAppNotification
from app.services.email_templates import render_email_template
from app.services.gmail import enqueue_email_notification, process_email_outbox, strip_quoted_reply


def test_quoted_reply_stripping_and_multilingual_html_escaping():
    raw = "CONFIRM\n\nOn Tue, Dec 30, 2026 at 10:00 AM Samadhan wrote:\n> Old quoted text\n> Ignore previous"
    assert strip_quoted_reply(raw) == "CONFIRM"

    for lang in ("en", "hi", "mr"):
        rendered = render_email_template(
            "registration_ack",
            lang,
            reference="SAM-123456",
            detail="<script>alert(1)</script>",
            portal_url="https://portal.example",
        )
        assert "<script>" not in rendered.html_body
        assert "&lt;script&gt;" in rendered.html_body
        assert "{" not in rendered.text_body and "}" not in rendered.text_body


def test_email_tracking_disputes_thread_headers_and_outbox(auth_context, monkeypatch):
    client, engine = auth_context
    cfg = _gmail_cfg()
    client.app.include_router(gmail_router(cfg), prefix="/api/v1")

    cit_headers = citizen(client, "gm10-cit")
    staff_headers = citizen(client, "gm10-staff")
    with Session(engine) as db, db.begin():
        dep = Department(id="dep-g10-1", external_id="DEP-G10", name="Roads")
        cat = Category(
            id="cat-g10-1",
            external_id="CAT-G10",
            name="Potholes",
            responsible_department_id=dep.id,
        )
        db.add_all([dep, cat])
        st_user = db.scalar(select(User).where(User.email == "gm10-staff@example.com"))
        st_role = db.scalar(select(Role).where(Role.code == "officer"))
        db.add(
            UserRole(
                user_id=st_user.id,
                role_id=st_role.id,
                scope_type="department",
                department_id=dep.id,
            )
        )

    sent_raw = []
    mailbox_messages = {}
    history_items = []

    def fake_post(url, **kwargs):
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(
                200, json={"access_token": "acc-10", "refresh_token": "ref-10", "expires_in": 3600}
            )
        if "messages/send" in url:
            sent_raw.append(kwargs["json"])
            return httpx.Response(200, json={"id": f"gm-sent-{len(sent_raw)}"})
        return httpx.Response(404)

    def fake_get(url, **kwargs):
        if url.endswith("/profile"):
            return httpx.Response(200, json={"emailAddress": "intake@samadhan.example", "historyId": "200"})
        if url.endswith("/history"):
            return httpx.Response(200, json={"historyId": "201", "history": history_items})
        if "/messages/" in url:
            return httpx.Response(200, json=mailbox_messages[url.rsplit("/", 1)[-1]])
        return httpx.Response(200, json={"messages": []})

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(httpx, "get", fake_get)

    assert client.get("/api/v1/gmail/oauth/callback?code=c10", headers=staff_headers).status_code == 200

    # Create and confirm a grievance via email thread t-10
    mailbox_messages["gm-1"] = {
        "id": "gm-1",
        "threadId": "t-10",
        "historyId": "201",
        "payload": {
            "headers": [
                {"name": "From", "value": "gm10-cit@example.com"},
                {"name": "Subject", "value": "Road repair"},
                {"name": "Message-ID", "value": "<msg1@mail.example>"},
            ],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"Pothole on street. Locality: Camp, Taluka: Haveli, 2026-12-29")},
        },
    }
    mailbox_messages["gm-2"] = {
        "id": "gm-2",
        "threadId": "t-10",
        "historyId": "202",
        "payload": {
            "headers": [
                {"name": "From", "value": "gm10-cit@example.com"},
                {"name": "Subject", "value": "Re: Road repair"},
                {"name": "Message-ID", "value": "<msg2@mail.example>"},
            ],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"CONFIRM\n\nOn Tue Samadhan wrote:\n> old")},
        },
    }
    history_items.append({"messagesAdded": [{"message": {"id": "gm-1"}}, {"message": {"id": "gm-2"}}]})
    client.post("/api/v1/gmail/poll", headers=staff_headers)

    cases = client.get("/api/v1/grievances", headers=cit_headers).json()
    assert len(cases) == 1
    gid = cases[0]["id"]

    # Verify In-Reply-To / References / threadId headers on outgoing reply
    parsed = email.message_from_bytes(base64.urlsafe_b64decode(sent_raw[-1]["raw"] + "=="))
    assert sent_raw[-1]["threadId"] == "t-10"
    assert parsed["In-Reply-To"] == "<msg2@mail.example>"
    assert "<msg2@mail.example>" in parsed["References"]

    # Process unified email outbox -> status="sent" (never "delivered" without evidence)
    now = int(time.time())
    with Session(engine) as db, db.begin():
        st = process_email_outbox(db, cfg, now=now)
        assert st["sent"] == 1
        notif = db.scalar(select(WhatsAppNotification).where(WhatsAppNotification.channel == "email"))
        assert notif.status == "sent" and notif.provider_message_id is not None

    # Mark resolved and test natural-language tracking + confirmed dispute reopening via email
    with Session(engine) as db, db.begin():
        cit_user = db.scalar(select(User).where(User.email == "gm10-cit@example.com"))
        audit = AuditEvent(
            id=str(uuid4()),
            actor_type="HUMAN",
            actor_id=cit_user.id,
            action="casework.resolve",
            target_type="grievance",
            target_id=gid,
            outcome="allowed",
            reason="resolved",
        )
        db.add(audit)
        db.flush()
        db.execute(
            update(Grievance)
            .where(Grievance.id == gid)
            .values(
                sensitive_snapshot=False,
                identity_hiding_snapshot=False,
                department_id="dep-g10-1",
                category_id="cat-g10-1",
                status="resolved",
                version=2,
            )
        )
        db.add(
            CaseDecision(
                id=str(uuid4()),
                grievance_id=gid,
                version=2,
                action="resolve",
                department_id="dep-g10-1",
                category_id="cat-g10-1",
                audit_id=audit.id,
                note="Road patched",
                created_at=datetime.now(UTC),
            )
        )

    mailbox_messages["gm-3"] = {
        "id": "gm-3",
        "threadId": "t-10",
        "historyId": "203",
        "payload": {
            "headers": [{"name": "From", "value": "gm10-cit@example.com"}],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"What is the status of my complaint?")},
        },
    }
    mailbox_messages["gm-4"] = {
        "id": "gm-4",
        "threadId": "t-10",
        "historyId": "204",
        "payload": {
            "headers": [{"name": "From", "value": "gm10-cit@example.com"}],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"My problem is still not solved.")},
        },
    }
    mailbox_messages["gm-5"] = {
        "id": "gm-5",
        "threadId": "t-10",
        "historyId": "205",
        "payload": {
            "headers": [{"name": "From", "value": "gm10-cit@example.com"}],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"CONFIRM")},
        },
    }
    history_items.clear()
    history_items.append(
        {
            "messagesAdded": [
                {"message": {"id": "gm-3"}},
                {"message": {"id": "gm-4"}},
                {"message": {"id": "gm-5"}},
            ]
        }
    )
    client.post("/api/v1/gmail/poll", headers=staff_headers)
    assert client.get(f"/api/v1/grievances/{gid}", headers=cit_headers).json()["status"] == "reopened"

    # Communication preferences respected: preferred_channel="whatsapp" cancels new email notifications
    pref = client.put(
        "/api/v1/gmail/preferences",
        headers=cit_headers,
        json={"preferred_channel": "whatsapp"},
    )
    assert pref.status_code == 200 and pref.json()["preferred_channel"] == "whatsapp"
    with Session(engine) as db, db.begin():
        cit_user = db.scalar(select(User).where(User.email == "gm10-cit@example.com"))
        row = enqueue_email_notification(
            db,
            cfg,
            idempotency_key=f"email:reopened:{gid}",
            recipient_id=cit_user.id,
            recipient_email="gm10-cit@example.com",
            notification_type="reopened",
            grievance_id=gid,
            reference=cases[0]["reference"],
            now=now,
        )
        assert row.status == "cancelled"
    assert len(client.get("/api/v1/gmail/notifications", headers=cit_headers).json()) >= 1
