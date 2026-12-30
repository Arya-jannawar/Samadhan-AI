"""Acceptance tests for Feature 5: WhatsApp voice notes & multilingual STT."""

import hmac
import json
import time

import httpx
from test_draft_api import BASE, citizen
from test_whatsapp_cloud import PHONE, URL, inbound, pair
from test_whatsapp_cloud import cloud as cloud

from app.services.whatsapp_voice import detect_audio_format

OGG_FIXTURE = b"OggS\x00\x02" + b"\x00" * 120


def audio_inbound(client, mid, media_id, phone=PHONE):
    value = {
        "metadata": {"phone_number_id": "123"},
        "messages": [
            {
                "id": mid,
                "from": phone,
                "type": "audio",
                "timestamp": str(int(time.time())),
                "audio": {"id": media_id, "mime_type": "audio/ogg; codecs=opus"},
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


def test_audio_format_validation_and_untrusted_media_rejection(cloud, monkeypatch):
    assert detect_audio_format(OGG_FIXTURE, 5_000_000) == (".ogg", "audio/ogg")
    assert detect_audio_format(b"RIFF\x24\x00\x00\x00WAVE" + b"\x00" * 100, 5_000_000) == (
        ".wav",
        "audio/wav",
    )
    assert detect_audio_format(b"OggS", 5_000_000) is None  # too small
    assert detect_audio_format(b"<html>bad</html>" + b"x" * 100, 5_000_000) is None
    assert detect_audio_format(OGG_FIXTURE, 50) is None  # oversized

    client, out = cloud
    owner = citizen(client, "wa-f5-sec")
    assert inbound(client, "f5-p1", pair(client, owner)).status_code == 200

    # Untrusted media URL returned by lookup is rejected safely without creating a grievance
    def fake_get(url, **kwargs):
        return httpx.Response(
            200,
            json={"url": "https://evil.example.org/payload.ogg", "mime_type": "audio/ogg"},
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    assert audio_inbound(client, "f5-evil", "media-evil-1").status_code == 200
    assert (
        "voice note" in out[-1]["text"]["body"].lower()
        or "व्हॉइस नोट" in out[-1]["text"]["body"]
    )
    assert client.get(BASE, headers=owner).json() == []


def test_voice_greetings_multilingual_continuity_and_confirmation(cloud, monkeypatch):
    client, out = cloud
    owner = citizen(client, "wa-f5-flow")
    assert inbound(client, "f5-p2", pair(client, owner)).status_code == 200

    transcripts = {
        "media-greet": "Hello",
        "media-hi": "मेरे वार्ड में पानी नहीं आ रहा है",
        "media-mr": "रस्त्यावर खड्डा आहे",
        "media-mix": "Ward 5 madhe street light band ahe",
        "media-clarify": "Locality: Model Colony, Taluka: Pune City, 2026-12-29",
        "media-sens": "Exposed wire sparking near school",
    }

    def fake_get(url, **kwargs):
        if "graph.facebook.com" in url:
            mid = url.rsplit("/", 1)[-1]
            return httpx.Response(
                200,
                json={
                    "url": f"https://lookaside.fbsbx.com/whatsapp_business/attachments/{mid}",
                    "mime_type": "audio/ogg",
                    "file_size": len(OGG_FIXTURE),
                },
            )
        return httpx.Response(200, content=OGG_FIXTURE)

    def fake_post(url, **kwargs):
        if "api.groq.com" in url:
            # Identify which test audio was uploaded via current counter
            return httpx.Response(200, json={"text": current_transcript["text"]})
        assert url == "https://graph.facebook.com/v23.0/123/messages"
        out.append(kwargs["json"])
        return httpx.Response(200, json={"messages": [{"id": f"wamid.v{len(out)}"}]})

    current_transcript = {"text": ""}
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "post", fake_post)

    # 1. Voice greeting does not create a grievance
    current_transcript["text"] = transcripts["media-greet"]
    assert audio_inbound(client, "v-gr-1", "media-greet").status_code == 200
    assert "Welcome to Samadhan AI" in out[-1]["text"]["body"]
    assert client.get(BASE, headers=owner).json() == []

    # 2. Mixed-language voice complaint creates draft, then voice clarification continues same draft
    current_transcript["text"] = transcripts["media-mix"]
    assert audio_inbound(client, "v-mix-1", "media-mix").status_code == 200
    assert len(client.get(BASE, headers=owner).json()) == 1

    # Duplicate audio event is ignored
    count_before = len(out)
    assert audio_inbound(client, "v-mix-1", "media-mix").status_code == 200
    assert len(out) == count_before

    # 3. Voice clarification fills locality/taluka/date and prompts confirmation
    current_transcript["text"] = transcripts["media-clarify"]
    assert audio_inbound(client, "v-cl-1", "media-clarify").status_code == 200
    assert "CONFIRM" in out[-1]["text"]["body"]

    # 4. Text correction + explicit confirmation registers exactly one grievance
    assert inbound(client, "v-corr-1", "Change locality to Shivaji Nagar").status_code == 200
    assert inbound(client, "v-conf-1", "CONFIRM").status_code == 200
    grievances = client.get("/api/v1/grievances", headers=owner).json()
    assert len(grievances) == 1
    assert grievances[0]["locality"] == "Shivaji Nagar"
    assert grievances[0]["taluka"] == "Pune City"

    # 5. Sensitive voice complaint routes to human review, never auto-confirmed
    current_transcript["text"] = transcripts["media-sens"]
    assert audio_inbound(client, "v-sens-1", "media-sens").status_code == 200
    assert (
        "human review" in out[-1]["text"]["body"].lower()
        or "मानवी तपासणी" in out[-1]["text"]["body"]
    )
    assert len(client.get("/api/v1/grievances", headers=owner).json()) == 1


def test_voice_provider_rate_limit_recovery(cloud, monkeypatch):
    client, out = cloud
    owner = citizen(client, "wa-f5-retry")
    assert inbound(client, "f5-p3", pair(client, owner)).status_code == 200

    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, **kw: (
            httpx.Response(
                200,
                json={"url": "https://lookaside.fbsbx.com/audio/1", "mime_type": "audio/ogg"},
            )
            if "graph.facebook.com" in url
            else httpx.Response(200, content=OGG_FIXTURE)
        ),
    )

    calls = {"n": 0}

    def flaky_post(url, **kwargs):
        if "api.groq.com" in url:
            calls["n"] += 1
            if calls["n"] == 1:
                return httpx.Response(429)
            return httpx.Response(200, json={"text": "Water pipe leaking"})
        out.append(kwargs["json"])
        return httpx.Response(200, json={"messages": [{"id": f"wamid.r{len(out)}"}]})

    monkeypatch.setattr(httpx, "post", flaky_post)
    assert audio_inbound(client, "v-retry-1", "media-retry").status_code == 503
    assert audio_inbound(client, "v-retry-1", "media-retry").status_code == 200
    assert len(client.get(BASE, headers=owner).json()) == 1
