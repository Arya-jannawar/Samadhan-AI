"""Acceptance tests for Feature 11: Unified omnichannel communication & cross-channel memory."""

import time

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_draft_api import BASE, citizen
from test_gmail_integration import _b64, _gmail_cfg
from test_whatsapp_cloud import PHONE, inbound, pair
from test_whatsapp_cloud import cloud as cloud

from app.api.v1.gmail import gmail_router
from app.core.whatsapp import WhatsAppSettings
from app.models import Department, Grievance, Role, User, UserRole
from app.models.whatsapp import OmnichannelMemory, WhatsAppNotification
from app.services.omnichannel import dispatch_with_fallback, normalize_channel_message


def test_channel_message_normalization():
    msg = normalize_channel_message(
        channel="whatsapp",
        conversation_id="conv-1",
        message_type="text",
        content="Water leak",
        citizen_id="u-1",
        provider_message_id="wamid.1",
        auth_verified=True,
    )
    assert msg.channel == "whatsapp" and msg.auth_verified and msg.internal_message_id


def test_cross_channel_resume_stale_confirmation_fallback_and_timeline(
    cloud, monkeypatch, auth_context
):
    client, out = cloud
    engine = auth_context[1]
    wa_cfg = WhatsAppSettings(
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
        templates_approved=False,
    )
    gm_cfg = _gmail_cfg()
    client.app.include_router(gmail_router(gm_cfg), prefix="/api/v1")

    owner = citizen(client, "omni-u1")
    other = citizen(client, "omni-u2")
    assert inbound(client, "om-p1", pair(client, owner)).status_code == 200

    # 1. Start a complete draft on WhatsApp (pending_confirmation=True, expected_draft_version=1)
    assert (
        inbound(client, "om-w1", "Water leak. Locality: Camp, Taluka: Haveli, 2026-12-29").status_code
        == 200
    )
    view = client.get("/api/v1/omnichannel/me", headers=owner).json()
    assert view["channels"]["whatsapp"]["connected"] is True
    assert view["memory"]["last_channel"] == "whatsapp"
    assert view["memory"]["pending_confirmation"] is True
    draft_id = view["memory"]["active_draft_id"]

    # 2. Resume/edit draft on Web Portal (bumps draft.version from 1 -> 2)
    sel = client.post(f"/api/v1/omnichannel/drafts/{draft_id}/select", headers=owner)
    assert sel.status_code == 200
    draft_obj = client.get(f"{BASE}/{draft_id}", headers=owner).json()
    upd = client.patch(
        f"{BASE}/{draft_id}",
        headers=owner,
        json={"expected_version": draft_obj["version"], "locality": "Shivaji Nagar"},
    )
    assert upd.status_code == 200 and upd.json()["version"] == draft_obj["version"] + 1

    # Restore pending_confirmation=True with stale expected_draft_version=1 to test stale guard
    with Session(engine) as db, db.begin():
        mem = db.scalar(select(OmnichannelMemory))
        mem.pending_confirmation = True
        mem.expected_draft_version = 1

    # Stale confirmation on WhatsApp detects version mismatch & asks to re-confirm
    assert inbound(client, "om-stale", "CONFIRM").status_code == 200
    assert "updated on another channel" in out[-1]["text"]["body"].lower()
    assert client.get("/api/v1/grievances", headers=owner).json() == []

    # Fresh CONFIRM now registers exactly one grievance
    assert inbound(client, "om-ok", "CONFIRM").status_code == 200
    cases = client.get("/api/v1/grievances", headers=owner).json()
    assert len(cases) == 1
    gid = cases[0]["id"]
    ref = cases[0]["reference"]

    # 3. Fallback notification: WhatsApp outside 24h window -> falls back to email outbox
    future = int(time.time()) + 90000
    with Session(engine) as db, db.begin():
        uid = db.get(Grievance, gid).owner_id
        res = dispatch_with_fallback(
            db,
            wa_cfg,
            gm_cfg,
            recipient_id=uid,
            notification_type="department_assigned",
            grievance_id=gid,
            reference=ref,
            phone_for_recipient=lambda _: PHONE,
            now=future,
        )
        assert res["channel"] == "email_fallback"
        em_row = db.scalar(
            select(WhatsAppNotification).where(
                WhatsAppNotification.grievance_id == gid,
                WhatsAppNotification.channel == "email",
            )
        )
        assert em_row is not None and em_row.status == "pending"

    # 4. Officer consolidated timeline & cross-account isolation
    assert client.get(f"/api/v1/omnichannel/grievances/{gid}/timeline", headers=other).status_code == 404
    officer = citizen(client, "omni-officer")
    with Session(engine) as db, db.begin():
        dep = Department(id="dep-om-1", external_id="DEP-OM", name="Water")
        db.add(dep)
        g = db.get(Grievance, gid)
        g.department_id = dep.id
        off_user = db.scalar(select(User).where(User.email == "omni-officer@example.com"))
        off_role = db.scalar(select(Role).where(Role.code == "officer"))
        db.add(
            UserRole(
                user_id=off_user.id,
                role_id=off_role.id,
                scope_type="department",
                department_id=dep.id,
            )
        )
    tl = client.get(f"/api/v1/omnichannel/grievances/{gid}/timeline", headers=officer)
    assert tl.status_code == 200
    assert tl.json()["reference"] == ref and "email" in tl.json()["channels_used"]

    # 5. Cross-channel tracking: Gmail tracks the WhatsApp-originated grievance
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kw: (
            httpx.Response(200, json={"access_token": "a", "refresh_token": "r", "expires_in": 3600})
            if "oauth2.googleapis.com" in url
            else httpx.Response(200, json={"id": "gm-sent"})
        ),
    )
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, **kw: (
            httpx.Response(200, json={"emailAddress": "intake@samadhan.example", "historyId": "300"})
            if url.endswith("/profile")
            else httpx.Response(
                200,
                json={
                    "historyId": "301",
                    "history": [{"messagesAdded": [{"message": {"id": "gm-track"}}]}],
                },
            )
            if url.endswith("/history")
            else httpx.Response(
                200,
                json={
                    "id": "gm-track",
                    "threadId": "t-om",
                    "historyId": "301",
                    "payload": {
                        "headers": [{"name": "From", "value": "omni-u1@example.com"}],
                        "mimeType": "text/plain",
                        "body": {"data": _b64(f"TRACK {ref}".encode())},
                    },
                },
            )
        ),
    )
    assert client.get("/api/v1/gmail/oauth/callback?code=c", headers=officer).status_code == 200
    assert client.post("/api/v1/gmail/poll", headers=officer).json()["processed"] == 1
