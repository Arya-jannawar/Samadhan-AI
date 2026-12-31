"""Tests for public (unpaired) WhatsApp intake, sender isolation, idempotency, and safety."""

import hashlib
import hmac
import json
import time

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.whatsapp import cloud_router
from app.core.whatsapp import WhatsAppSettings
from app.models import Grievance, GrievanceDraft


def _signed_post(client, secret: str, phone: str, mid: str, text: str):
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "456",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"phone_number_id": "123"},
                            "messages": [
                                {
                                    "from": phone,
                                    "id": mid,
                                    "timestamp": str(int(time.time())),
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post(
        "/api/v1/whatsapp/webhook",
        content=raw,
        headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
    )


def test_public_whatsapp_intake_greeting_confirmation_isolation_and_idempotency(
    auth_context, monkeypatch
):
    client, engine = auth_context
    secret = "public-wa-secret-32-chars-minimum"
    cfg = WhatsAppSettings(
        _env_file=None,
        enabled=True,
        app_secret=secret,
        verify_token="verify-tok",
        access_token="access-tok",
        phone_number_id="123",
        business_account_id="456",
        business_number="15556336244",
        api_version="v23.0",
        portal_url="https://portal.example",
    )
    client.app.include_router(cloud_router(cfg), prefix="/api/v1")

    sent_replies: list[str] = []
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kw: (
            sent_replies.append(kw.get("json", {}).get("text", {}).get("body", "")),
            httpx.Response(200, json={"messages": [{"id": f"wamid.out.{len(sent_replies)}"}]}),
        )[1],
    )

    # 1. Greeting from unpaired sender creates NO draft and NO grievance
    assert _signed_post(client, secret, "919876500001", "mid-g1", "Hello").status_code == 200
    assert "Welcome" in sent_replies[-1]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(GrievanceDraft)) == 0
        assert db.scalar(select(func.count()).select_from(Grievance)) == 0

    # 2. Complaint creates a draft, NOT a grievance, before explicit confirmation
    assert (
        _signed_post(
            client, secret, "919876500001", "mid-c1", "Broken water pipe leaking in Ward 5, Nanded"
        ).status_code
        == 200
    )
    assert "draft" in sent_replies[-1].lower() or "summary" in sent_replies[-1].lower()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(GrievanceDraft)) == 1
        assert db.scalar(select(func.count()).select_from(Grievance)) == 0

    # 3. Duplicate webhook delivery (same mid-c1) is idempotent
    assert (
        _signed_post(
            client, secret, "919876500001", "mid-c1", "Broken water pipe leaking in Ward 5, Nanded"
        ).status_code
        == 200
    )
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(GrievanceDraft)) == 1

    # 4. Explicit confirmation creates exactly one grievance
    assert _signed_post(client, secret, "919876500001", "mid-ok1", "CONFIRM").status_code == 200
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Grievance)) == 1

    # 5. Another unpaired sender is isolated and sensitive complaint stays in human review
    assert (
        _signed_post(
            client, secret, "919876500002", "mid-s1", "Harassment by local official in Ward 2, Nanded"
        ).status_code
        == 200
    )
    assert _signed_post(client, secret, "919876500002", "mid-s2", "CONFIRM").status_code == 200
    with Session(engine) as db:
        rows = list(db.scalars(select(Grievance).order_by(Grievance.created_at.asc())).all())
        assert len(rows) == 2
        assert rows[0].owner_id != rows[1].owner_id
        assert rows[1].status == "awaiting_human_review"


def _signed_audio_post(client, secret: str, phone: str, mid: str, media_id: str):
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "456",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"phone_number_id": "123"},
                            "messages": [
                                {
                                    "from": phone,
                                    "id": mid,
                                    "timestamp": str(int(time.time())),
                                    "type": "audio",
                                    "audio": {"id": media_id, "mime_type": "audio/ogg; codecs=opus"},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post(
        "/api/v1/whatsapp/webhook",
        content=raw,
        headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
    )


def test_public_whatsapp_audio_transcript_duplicate_and_provider_failure(
    auth_context, monkeypatch
):
    client, engine = auth_context
    secret = "public-wa-audio-secret-32-chars-min"
    cfg = WhatsAppSettings(
        _env_file=None,
        enabled=True,
        app_secret=secret,
        verify_token="verify-tok",
        access_token="access-tok",
        phone_number_id="123",
        business_account_id="456",
        business_number="15556336244",
        api_version="v23.0",
        portal_url="https://portal.example",
    )
    client.app.include_router(cloud_router(cfg), prefix="/api/v1")

    ogg = b"OggS\x00\x02" + b"\x00" * 120
    sent_replies: list[str] = []
    stt_mode = {"fail": False}

    def fake_get(url, **kw):
        if "graph.facebook.com" in url:
            mid = url.rsplit("/", 1)[-1]
            return httpx.Response(
                200,
                json={
                    "url": f"https://lookaside.fbsbx.com/whatsapp_business/attachments/{mid}",
                    "mime_type": "audio/ogg",
                    "file_size": len(ogg),
                },
            )
        return httpx.Response(200, content=ogg)

    def fake_post(url, **kw):
        if "api.groq.com" in url:
            if stt_mode["fail"]:
                return httpx.Response(400, json={"error": "bad audio"})
            return httpx.Response(
                200,
                json={"text": "Streetlight broken in Model Colony, Taluka Nanded on 2026-12-28"},
            )
        sent_replies.append(kw.get("json", {}).get("text", {}).get("body", ""))
        return httpx.Response(200, json={"messages": [{"id": f"wamid.out.{len(sent_replies)}"}]})

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")

    # 1. Audio complaint transcribes into draft and replies with transcript + summary + CONFIRM prompt
    assert _signed_audio_post(client, secret, "919876500010", "mid-a1", "media-ok-1").status_code == 200
    assert "Transcript:" in sent_replies[-1]
    assert "CONFIRM" in sent_replies[-1]
    with Session(engine) as db:
        drafts = list(db.scalars(select(GrievanceDraft)).all())
        assert len(drafts) == 1
        assert "Streetlight broken" in drafts[0].complaint_text
        assert db.scalar(select(func.count()).select_from(Grievance)) == 0

    # 2. Duplicate audio webhook delivery creates no duplicate draft
    assert _signed_audio_post(client, secret, "919876500010", "mid-a1", "media-ok-1").status_code == 200
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(GrievanceDraft)) == 1

    # 3. Provider failure returns clear fallback and creates no draft
    stt_mode["fail"] = True
    assert _signed_audio_post(client, secret, "919876500011", "mid-a2", "media-fail-1").status_code == 200
    assert "voice note" in sent_replies[-1].lower()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(GrievanceDraft)) == 1
