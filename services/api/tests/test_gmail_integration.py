"""Acceptance tests for Feature 9: Gmail OAuth 2.0, polling, parsing, and grievance intake."""

import base64
import time

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_draft_api import BASE, citizen

from app.api.v1.gmail import gmail_router
from app.core.gmail import GmailSettings
from app.models import Department, DraftAttachment, Role, User, UserRole
from app.models.gmail import GmailConnection


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _gmail_cfg() -> GmailSettings:
    return GmailSettings(
        _env_file=None,
        enabled=True,
        client_id="client-id",
        client_secret="client-secret",
        redirect_uri="https://portal.example/api/v1/gmail/oauth/callback",
        mailbox="intake@samadhan.example",
        intake_label="SAMADHAN_INTAKE",
        portal_url="https://portal.example",
    )


def test_gmail_settings_validation():
    assert not GmailSettings(_env_file=None, enabled=False).enabled
    with pytest.raises(ValidationError):
        GmailSettings(_env_file=None, enabled=True, client_id="")


def test_gmail_oauth_polling_thread_continuity_and_security(auth_context, monkeypatch):
    client, engine = auth_context
    cfg = _gmail_cfg()
    client.app.include_router(gmail_router(cfg), prefix="/api/v1")

    cit_headers = citizen(client, "gmail-cit")
    other_headers = citizen(client, "gmail-other")
    staff_headers = citizen(client, "gmail-staff")
    with Session(engine) as db, db.begin():
        dep = Department(id="dep-gm-1", external_id="DEP-GM", name="Roads")
        db.add(dep)
        st_user = db.scalar(select(User).where(User.email == "gmail-staff@example.com"))
        st_role = db.scalar(select(Role).where(Role.code == "officer"))
        db.add(
            UserRole(
                user_id=st_user.id,
                role_id=st_role.id,
                scope_type="department",
                department_id=dep.id,
            )
        )

    # Citizens cannot access staff Gmail endpoints
    assert client.get("/api/v1/gmail/status", headers=cit_headers).status_code == 404

    sent_replies = []
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32

    def fake_post(url, **kwargs):
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(
                200,
                json={"access_token": "acc-1", "refresh_token": "ref-1", "expires_in": 3600},
            )
        if "messages/send" in url:
            sent_replies.append(kwargs["json"])
            return httpx.Response(200, json={"id": f"sent-{len(sent_replies)}"})
        return httpx.Response(404)

    mailbox_messages = {}
    history_items = []

    def fake_get(url, **kwargs):
        if url.endswith("/profile"):
            return httpx.Response(200, json={"emailAddress": "intake@samadhan.example", "historyId": "100"})
        if url.endswith("/history"):
            return httpx.Response(200, json={"historyId": "101", "history": history_items})
        if "/attachments/" in url:
            return httpx.Response(200, json={"data": _b64(png_bytes)})
        if "/messages/" in url:
            mid = url.rsplit("/", 1)[-1]
            return httpx.Response(200, json=mailbox_messages[mid])
        return httpx.Response(200, json={"messages": []})

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(httpx, "get", fake_get)

    # OAuth connect & status never leaks tokens
    assert client.get("/api/v1/gmail/oauth/start", headers=staff_headers).status_code == 200
    cb = client.get("/api/v1/gmail/oauth/callback?code=auth-code-1", headers=staff_headers)
    assert cb.status_code == 200 and cb.json()["status"] == "connected"
    st = client.get("/api/v1/gmail/status", headers=staff_headers).json()
    assert st["status"] == "connected" and "acc-1" not in str(st) and "ref-1" not in str(st)

    # 1. Automated newsletter / loop ignored; unknown sender gets verification notice;
    #    verified citizen starts HTML email draft with PNG attachment
    mailbox_messages["m-auto"] = {
        "id": "m-auto",
        "threadId": "t-auto",
        "historyId": "101",
        "payload": {
            "headers": [
                {"name": "From", "value": "newsletter@example.org"},
                {"name": "Subject", "value": "Weekly digest"},
                {"name": "Precedence", "value": "bulk"},
            ],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"Promotional email")},
        },
    }
    mailbox_messages["m-unk"] = {
        "id": "m-unk",
        "threadId": "t-unk",
        "historyId": "101",
        "payload": {
            "headers": [
                {"name": "From", "value": "stranger@example.com"},
                {"name": "Subject", "value": "Water issue"},
            ],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"Pipe leaking")},
        },
    }
    mailbox_messages["m-1"] = {
        "id": "m-1",
        "threadId": "t-1",
        "historyId": "101",
        "payload": {
            "headers": [
                {"name": "From", "value": "Gmail Citizen <gmail-cit@example.com>"},
                {"name": "Subject", "value": "Broken road"},
            ],
            "mimeType": "multipart/mixed",
            "parts": [
                {
                    "mimeType": "text/html",
                    "body": {"data": _b64(b"<script>alert(1)</script><p>Big pothole on main road</p>")},
                },
                {
                    "mimeType": "image/png",
                    "filename": "road.png",
                    "body": {"attachmentId": "att-1", "size": len(png_bytes)},
                },
            ],
        },
    }
    history_items.append(
        {"messagesAdded": [{"message": {"id": "m-auto"}}, {"message": {"id": "m-unk"}}, {"message": {"id": "m-1"}}]}
    )

    poll1 = client.post("/api/v1/gmail/poll", headers=staff_headers).json()
    assert poll1 == {"processed": 2, "ignored": 1}
    drafts = client.get(BASE, headers=cit_headers).json()
    assert len(drafts) == 1 and "alert(1)" not in drafts[0]["complaint_text"]
    with Session(engine) as db:
        assert db.get(DraftAttachment, drafts[0]["id"]) is not None

    # 2. Cross-account hijack on same threadId blocked; verified citizen clarifies & confirms
    mailbox_messages["m-hijack"] = {
        "id": "m-hijack",
        "threadId": "t-1",
        "historyId": "102",
        "payload": {
            "headers": [{"name": "From", "value": "gmail-other@example.com"}],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"CONFIRM")},
        },
    }
    mailbox_messages["m-2"] = {
        "id": "m-2",
        "threadId": "t-1",
        "historyId": "103",
        "payload": {
            "headers": [{"name": "From", "value": "gmail-cit@example.com"}],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"Locality: Deccan, Taluka: Haveli, 2026-12-29")},
        },
    }
    mailbox_messages["m-3"] = {
        "id": "m-3",
        "threadId": "t-1",
        "historyId": "104",
        "payload": {
            "headers": [{"name": "From", "value": "gmail-cit@example.com"}],
            "mimeType": "text/plain",
            "body": {"data": _b64(b"CONFIRM")},
        },
    }
    history_items.clear()
    history_items.append(
        {
            "messagesAdded": [
                {"message": {"id": "m-hijack"}},
                {"message": {"id": "m-2"}},
                {"message": {"id": "m-3"}},
            ]
        }
    )
    client.post("/api/v1/gmail/poll", headers=staff_headers)
    assert len(client.get("/api/v1/grievances", headers=cit_headers).json()) == 1
    assert len(client.get("/api/v1/grievances", headers=other_headers).json()) == 0

    # 3. Revoked token detection & disconnect
    with Session(engine) as db, db.begin():
        conn = db.get(GmailConnection, "intake@samadhan.example")
        conn.token_expires_at = int(time.time()) - 100
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: httpx.Response(400, json={"error": "invalid_grant"}))
    assert client.post("/api/v1/gmail/poll", headers=staff_headers).status_code == 401
    assert client.get("/api/v1/gmail/status", headers=staff_headers).json()["status"] == "revoked"
    assert client.delete("/api/v1/gmail/connection", headers=staff_headers).json()["status"] == "disconnected"
