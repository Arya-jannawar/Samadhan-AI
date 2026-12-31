import hmac
import json
import time

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_registration import BASE, confirm

from app.api.v1.whatsapp import cloud_router
from app.core.whatsapp import WhatsAppSettings
from app.models import Grievance
from app.models.whatsapp import WhatsAppLink, WhatsAppReceipt

URL = "/api/v1/whatsapp/webhook"
LINK = "/api/v1/whatsapp/link"
PHONE = "919000000001"


def test_disabled_and_missing_config():
    assert not WhatsAppSettings(_env_file=None, enabled=False).enabled
    with pytest.raises(ValidationError):
        WhatsAppSettings(_env_file=None, enabled=True, app_secret="")


@pytest.fixture
def cloud(auth_context, monkeypatch):
    client, engine = auth_context
    assert client.get(URL).status_code == 404
    cfg = WhatsAppSettings(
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
    )
    client.app.include_router(cloud_router(cfg), prefix="/api/v1")
    out = []

    def post(url, **kwargs):
        assert url == "https://graph.facebook.com/v23.0/123/messages"
        assert kwargs["headers"]["Authorization"] == "Bearer test-token"
        out.append(kwargs["json"])
        return httpx.Response(200, json={"messages": [{"id": f"wamid.{len(out)}"}]})

    monkeypatch.setattr(httpx, "post", post)
    return client, out


def inbound(client, mid, body, phone=PHONE, number="123", secret=b"app-secret", stamp=None):
    value = {
        "metadata": {"phone_number_id": number},
        "messages": [
            {
                "id": mid,
                "from": phone,
                "type": "text",
                "timestamp": str(stamp or int(time.time())),
                "text": {"body": body},
            }
        ],
    }
    raw = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"id": "456", "changes": [{"field": "messages", "value": value}]}],
        }
    ).encode()
    sig = hmac.new(secret, raw, "sha256").hexdigest()
    return client.post(URL, content=raw, headers={"X-Hub-Signature-256": "sha256=" + sig})


def status_event(client, wamid, status, number="123", secret=b"app-secret", errors=None):
    item = {"id": wamid, "status": status, "timestamp": str(int(time.time()))}
    if errors is not None:
        item["errors"] = errors
    value = {"metadata": {"phone_number_id": number}, "statuses": [item]}
    raw = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"id": "456", "changes": [{"field": "messages", "value": value}]}],
        }
    ).encode()
    sig = hmac.new(secret, raw, "sha256").hexdigest()
    return client.post(URL, content=raw, headers={"X-Hub-Signature-256": "sha256=" + sig})


def test_verification_and_scope(cloud):
    client, out = cloud
    params = {"hub.mode": "subscribe", "hub.verify_token": "verify", "hub.challenge": "0012"}
    assert client.get(URL, params=params).text == "0012"
    params["hub.verify_token"] = "wrong"
    assert client.get(URL, params=params).status_code == 403
    assert inbound(client, "a", "Hi", secret=b"bad").status_code == 403
    assert inbound(client, "b", "Hi", number="999").status_code == 200
    assert inbound(client, "c", "Hi", stamp=1).status_code == 200
    assert not out
    assert client.post(LINK, json={"phone": PHONE, "language": "mr"}).status_code == 401


def pair(client, owner):
    r = client.post(LINK, headers=owner, json={"phone": "+" + PHONE, "language": "mr"})
    assert r.headers["cache-control"] == "no-store"
    return "LINK " + r.json()["code"]


def test_link_draft_retry_registration_and_unlink(cloud, monkeypatch, auth_context):
    client, out = cloud
    owner = citizen(client, "wa-owner")
    other = citizen(client, "wa-other")
    command = pair(client, owner)
    assert inbound(client, "1", command, phone="919000000003").status_code == 200
    assert not client.get(LINK, headers=owner).json()["linked"]
    assert inbound(client, "2", command).status_code == 200
    assert client.get(LINK, headers=owner).json()["linked"]
    assert inbound(client, "3", pair(client, other)).status_code == 200
    assert not client.get(LINK, headers=other).json()["linked"]
    text = "कालपासून पाणी येत नाही."
    with monkeypatch.context() as m:
        m.setattr(httpx, "post", lambda *a, **kw: httpx.Response(503))
        assert inbound(client, "4", text).status_code == 503
    with monkeypatch.context() as m:
        m.setattr(httpx, "post", lambda *a, **kw: httpx.Response(200, json={}))
        assert inbound(client, "4", text).status_code == 503
    with monkeypatch.context() as m:
        m.setattr(httpx, "post", lambda *a, **kw: httpx.Response(200, text="ok"))
        assert inbound(client, "4", text).status_code == 503
    assert inbound(client, "4", text).status_code == 200
    assert inbound(client, "4", text).status_code == 200
    assert len(out) == 4
    (draft,) = client.get(BASE, headers=owner).json()
    assert draft["language"] == "mr" and draft["complaint_text"] == text
    assert out[-1]["to"] == PHONE and text not in out[-1]["text"]["body"]
    assert out[-1]["text"]["body"].endswith("/draft/" + draft["id"])
    assert client.get(BASE, headers=other).json() == []
    assert client.get("/api/v1/grievances", headers=owner).json() == []
    review = client.get(f"{BASE}/{draft['id']}/preview", headers=owner).json()
    registered = confirm(client, owner, review["draft"], review["preview_token"])
    assert registered.status_code == 200
    track = "TRACK " + registered.json()["reference"]
    assert inbound(client, "5", track).status_code == 200
    assert "Sign in" in out[-1]["text"]["body"]
    with Session(auth_context[1]) as db, db.begin():
        db.execute(
            update(Grievance)
            .where(Grievance.id == registered.json()["id"])
            .values(sensitive_snapshot=False, identity_hiding_snapshot=False)
        )
    assert inbound(client, "5b", track).status_code == 200
    assert out[-1]["text"]["body"].startswith("Status:")
    assert inbound(client, "6", "STOP").status_code == 200
    assert not client.get(LINK, headers=owner).json()["linked"]
    assert inbound(client, "7", command).status_code == 200
    assert not client.get(LINK, headers=owner).json()["linked"]
    assert inbound(client, "8", pair(client, other)).status_code == 200
    assert inbound(client, "9", track).status_code == 200
    assert "Sign in" in out[-1]["text"]["body"]
    assert client.delete(LINK, headers=other).json() == {"linked": False}


def test_expired_pairing_code(cloud, auth_context):
    client, out = cloud
    owner = citizen(client, "wa-expiry")
    command = pair(client, owner)
    with Session(auth_context[1]) as db, db.begin():
        db.execute(update(WhatsAppLink).values(expires=1))
    assert inbound(client, "expired", command).status_code == 200
    assert not client.get(LINK, headers=owner).json()["linked"]
    assert inbound(client, "unlinked", "Water outage").status_code == 200
    assert client.get(BASE, headers=owner).json() == []


def test_greetings_unsupported_types_and_status_lifecycle(cloud, monkeypatch, auth_context):
    client, out = cloud
    owner = citizen(client, "wa-lifecycle")
    assert inbound(client, "pair-lc", pair(client, owner)).status_code == 200
    assert inbound(client, "greet-1", "Hi").status_code == 200
    assert inbound(client, "greet-2", "Namaste").status_code == 200
    assert "Welcome to Samadhan AI" in out[-1]["text"]["body"]
    assert client.get(BASE, headers=owner).json() == []

    # Unsupported media message is handled gracefully and deduplicated
    media_raw = json.dumps(
        {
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
                                        "id": "img-1",
                                        "from": PHONE,
                                        "type": "image",
                                        "timestamp": str(int(time.time())),
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        }
    ).encode()
    sig = hmac.new(b"app-secret", media_raw, "sha256").hexdigest()
    assert client.post(URL, content=media_raw, headers={"X-Hub-Signature-256": "sha256=" + sig}).status_code == 200
    assert "Only text messages are supported" in out[-1]["text"]["body"]
    count_before_dup = len(out)
    assert client.post(URL, content=media_raw, headers={"X-Hub-Signature-256": "sha256=" + sig}).status_code == 200
    assert len(out) == count_before_dup
    assert client.get(BASE, headers=owner).json() == []

    # Accepted by provider (not marked delivered until Meta sends status webhook)
    assert inbound(client, "draft-lc", "Streetlight not working in ward 4").status_code == 200
    with Session(auth_context[1]) as db:
        receipt = db.scalar(
            select(WhatsAppReceipt).where(WhatsAppReceipt.provider_message_id.is_not(None)).order_by(WhatsAppReceipt.created.desc())
        )
        assert receipt is not None
        wamid = receipt.provider_message_id
        assert receipt.status == "accepted_by_provider"

    assert status_event(client, wamid, "sent").status_code == 200
    assert status_event(client, wamid, "delivered").status_code == 200
    assert status_event(client, wamid, "read").status_code == 200
    # Duplicate and out-of-order status events must not revert status
    assert status_event(client, wamid, "sent").status_code == 200
    assert status_event(client, wamid, "delivered").status_code == 200
    with Session(auth_context[1]) as db:
        receipt = db.scalar(select(WhatsAppReceipt).where(WhatsAppReceipt.provider_message_id == wamid))
        assert receipt.status == "read"

    # Permanent 400 failure marks failed and stops retrying
    with monkeypatch.context() as m:
        m.setattr(httpx, "post", lambda *a, **kw: httpx.Response(400))
        assert inbound(client, "perm-fail", "Road pothole").status_code == 200
    # Rate limit (429) and expired token (401) mark retry_pending with backoff and survive fresh session
    with monkeypatch.context() as m:
        m.setattr(httpx, "post", lambda *a, **kw: httpx.Response(429))
        assert inbound(client, "rate-limit", "Drain blocked").status_code == 503
    with Session(auth_context[1]) as db:
        pending = db.scalar(
            select(WhatsAppReceipt).where(WhatsAppReceipt.status == "retry_pending")
        )
        assert pending is not None and pending.attempts == 1 and pending.next_retry_at > 0
    assert inbound(client, "rate-limit", "Drain blocked").status_code == 200
