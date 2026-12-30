"""Acceptance tests for Feature 6: WhatsApp image evidence & GPS location processing."""

import hmac
import json
import struct
import time

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_draft_api import BASE, citizen
from test_whatsapp_cloud import PHONE, URL, inbound, pair
from test_whatsapp_cloud import cloud as cloud

from app.models import Department, Grievance, Role, User, UserRole
from app.models.whatsapp import WhatsAppEvidence
from app.services.whatsapp_media import parse_location


def _png_bytes(width: int = 16, height: int = 16) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00" * 16


def _jpeg_bytes() -> bytes:
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


def image_inbound(client, mid, media_id, caption="", phone=PHONE):
    img = {"id": media_id, "mime_type": "image/png"}
    if caption:
        img["caption"] = caption
    value = {
        "metadata": {"phone_number_id": "123"},
        "messages": [
            {
                "id": mid,
                "from": phone,
                "type": "image",
                "timestamp": str(int(time.time())),
                "image": img,
            }
        ],
    }
    raw = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"id": "456", "changes": [{"field": "messages", "value": value}]}],
        }
    ).encode()
    sig = hmac.new(b"app-secret", raw, "sha256").hexdigest()
    return client.post(URL, content=raw, headers={"X-Hub-Signature-256": "sha256=" + sig})


def location_inbound(client, mid, lat, lon, name=None, address=None, phone=PHONE):
    loc = {"latitude": lat, "longitude": lon}
    if name is not None:
        loc["name"] = name
    if address is not None:
        loc["address"] = address
    value = {
        "metadata": {"phone_number_id": "123"},
        "messages": [
            {
                "id": mid,
                "from": phone,
                "type": "location",
                "timestamp": str(int(time.time())),
                "location": loc,
            }
        ],
    }
    raw = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"id": "456", "changes": [{"field": "messages", "value": value}]}],
        }
    ).encode()
    sig = hmac.new(b"app-secret", raw, "sha256").hexdigest()
    return client.post(URL, content=raw, headers={"X-Hub-Signature-256": "sha256=" + sig})


def test_location_validation_and_decompression_bomb_guard(cloud, monkeypatch):
    assert parse_location({"latitude": 18.5204, "longitude": 73.8567}) is not None
    assert parse_location({"latitude": 91.0, "longitude": 73.85}) is None
    assert parse_location({"latitude": 18.5, "longitude": -181.0}) is None
    assert parse_location({"latitude": True, "longitude": 73.8}) is None

    client, out = cloud
    owner = citizen(client, "wa-f6-sec")
    assert inbound(client, "f6-p1", pair(client, owner)).status_code == 200

    # Invalid coordinates rejected without creating draft
    assert location_inbound(client, "f6-badloc", 120.0, 73.0).status_code == 200
    assert client.get(BASE, headers=owner).json() == []

    # Decompression bomb PNG (dimensions > 4096x4096) rejected safely
    bomb = _png_bytes(width=10000, height=10000)
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, **kw: (
            httpx.Response(
                200,
                json={"url": "https://lookaside.fbsbx.com/img/bomb", "mime_type": "image/png"},
            )
            if "graph.facebook.com" in url
            else httpx.Response(200, content=bomb)
        ),
    )
    assert image_inbound(client, "f6-bomb", "img-bomb").status_code == 200
    assert client.get(BASE, headers=owner).json() == []


def test_multimodal_continuity_officer_access_and_isolation(cloud, monkeypatch, auth_context):
    client, out = cloud
    owner = citizen(client, "wa-f6-owner")
    other = citizen(client, "wa-f6-other")
    assert inbound(client, "f6-p2", pair(client, owner)).status_code == 200

    png1 = _png_bytes(32, 32)
    jpg2 = _jpeg_bytes()
    images = {"img-1": png1, "img-2": jpg2}

    def fake_get(url, **kwargs):
        if "graph.facebook.com" in url:
            mid = url.rsplit("/", 1)[-1]
            mime = "image/png" if mid == "img-1" else "image/jpeg"
            return httpx.Response(
                200,
                json={"url": f"https://lookaside.fbsbx.com/img/{mid}", "mime_type": mime},
            )
        mid = url.rsplit("/", 1)[-1]
        return httpx.Response(200, content=images[mid])

    monkeypatch.setattr(httpx, "get", fake_get)

    # 1. Image without caption saves evidence and asks for description (no grievance yet)
    assert image_inbound(client, "f6-img-1", "img-1").status_code == 200
    assert client.get(BASE, headers=owner).json() == []

    # 2. Text complaint creates draft and automatically links pending photo
    assert inbound(client, "f6-txt-1", "Broken water pipe near market").status_code == 200
    (draft,) = client.get(BASE, headers=owner).json()

    # 3. Second image (JPEG) attaches to same draft; duplicate webhook is ignored
    assert image_inbound(client, "f6-img-2", "img-2").status_code == 200
    count_before = len(out)
    assert image_inbound(client, "f6-img-2", "img-2").status_code == 200
    assert len(out) == count_before

    # 4. GPS location with uncertain locality asks citizen to confirm locality & taluka
    assert location_inbound(client, "f6-loc-1", 18.5204, 73.8567, name="Main Market").status_code == 200

    # 5. Clarify locality/taluka/date -> summary shows Photos: 2 and Location: shared
    assert (
        inbound(client, "f6-cl-1", "Locality: Deccan, Taluka: Haveli, 2026-12-29").status_code
        == 200
    )
    summary_msg = out[-1]["text"]["body"]
    assert "Photos: 2" in summary_msg and "Location: shared" in summary_msg and "CONFIRM" in summary_msg

    # 6. Explicit confirmation creates exactly one grievance
    assert inbound(client, "f6-conf-1", "CONFIRM").status_code == 200
    grievances = client.get("/api/v1/grievances", headers=owner).json()
    assert len(grievances) == 1
    gid = grievances[0]["id"]

    # 7. Owner & authorized officer can view evidence & download; unauthorized citizen gets 404
    ev_list = client.get(f"/api/v1/whatsapp/evidence/grievances/{gid}", headers=owner)
    assert ev_list.status_code == 200 and len(ev_list.json()) == 3  # 2 images + 1 location
    assert (
        client.get(f"/api/v1/whatsapp/evidence/grievances/{gid}", headers=other).status_code
        == 404
    )
    officer_headers = citizen(client, "wa-f6-officer")
    with Session(auth_context[1]) as db, db.begin():
        dep = Department(id="dep-f6-1", external_id="DEP-F6", name="Water Supply")
        db.add(dep)
        case = db.get(Grievance, gid)
        case.department_id = dep.id
        off_user = db.scalar(select(User).where(User.email == "wa-f6-officer@example.com"))
        off_role = db.scalar(select(Role).where(Role.code == "officer"))
        assert off_user is not None and off_role is not None
        db.add(
            UserRole(
                user_id=off_user.id,
                role_id=off_role.id,
                scope_type="department",
                department_id=dep.id,
            )
        )
    officer_ev = client.get(
        f"/api/v1/whatsapp/evidence/grievances/{gid}", headers=officer_headers
    )
    assert officer_ev.status_code == 200 and len(officer_ev.json()) == 3
    first_img_id = next(e["id"] for e in officer_ev.json() if e["evidence_type"] == "image")
    dl = client.get(
        f"/api/v1/whatsapp/evidence/files/{first_img_id}", headers=officer_headers
    )
    assert dl.status_code == 200 and dl.content == png1
    assert (
        client.get(f"/api/v1/whatsapp/evidence/files/{first_img_id}", headers=other).status_code
        == 404
    )
    with Session(auth_context[1]) as db:
        rows = list(db.scalars(select(WhatsAppEvidence).where(WhatsAppEvidence.draft_id == draft["id"])))
        assert len(rows) == 3
