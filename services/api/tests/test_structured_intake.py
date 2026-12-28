"""Bounded structured-intake routes; only reviewed fictional fixtures reach the provider."""

import json

import httpx
import pytest
from test_draft_api import citizen
from test_voice_actions import provider, reply

from app.services.intake_provider import FallbackIntakeProvider, OpenAIIntakeProvider
from app.services.voice_provider import GroqIntakeProvider


def test_intake_provider_gate(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("SAMADHAN_STRUCTURED_INTAKE", "approved")
    assert not OpenAIIntakeProvider().available
    assert not GroqIntakeProvider().available
    monkeypatch.setenv("OPENAI_API_KEY", "fictional")
    assert OpenAIIntakeProvider().available
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "fictional")
    assert GroqIntakeProvider().available


def test_openai_intake_http(auth_context):
    def fake(request):
        assert "api.openai.com" in str(request.url)
        projection = json.loads(json.loads(request.content)["messages"][1]["content"])
        field = next(iter(projection["missing"]), "incident_date")
        result = dict(
            summary="OpenAI summary",
            issue="water_service",
            missing=list(projection["missing"]),
            category=None,
            department=None,
            clarification_field=field,
            clarification="?",
            reason="insufficient_information",
        )
        return reply(
            {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(result)}}]}
        )

    client, _engine = auth_context
    from pydantic import SecretStr

    client.app.state.intake_provider = OpenAIIntakeProvider(
        credential=SecretStr("fictional"), transport=httpx.MockTransport(fake)
    )
    owner = citizen(client, "owner")
    draft = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={"complaint_text": "Fictional water issue", "language": "en"},
    ).json()
    headers = owner | {"X-Structured-Intake-Consent": "explicit"}
    out = client.post(
        f"/api/v1/grievance-drafts/{draft['id']}/structured-intake",
        headers=headers,
        json={"expected_version": 1},
    ).json()
    assert out["advisory"]["provider"] == "openai_intake"
    assert out["advisory"]["summary"] == "OpenAI summary"


def test_intake_fallback_to_groq(auth_context):
    calls = {"openai": 0, "groq": 0}

    def openai_fail(request):
        calls["openai"] += 1
        return reply({}, 503)

    def groq_ok(request):
        calls["groq"] += 1
        projection = json.loads(json.loads(request.content)["messages"][1]["content"])
        field = next(iter(projection["missing"]), "incident_date")
        result = dict(
            summary="Groq fallback summary",
            issue="water_service",
            missing=list(projection["missing"]),
            category=None,
            department=None,
            clarification_field=field,
            clarification="?",
            reason="insufficient_information",
        )
        return reply(
            {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(result)}}]}
        )

    from pydantic import SecretStr

    primary = OpenAIIntakeProvider(
        credential=SecretStr("fictional"), transport=httpx.MockTransport(openai_fail)
    )
    fallback = GroqIntakeProvider(credential=SecretStr("fictional"), transport=httpx.MockTransport(groq_ok))
    client, _engine = auth_context
    client.app.state.intake_provider = FallbackIntakeProvider(primary, fallback)
    owner = citizen(client, "owner")
    draft = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={"complaint_text": "Fictional water issue", "language": "en"},
    ).json()
    headers = owner | {"X-Structured-Intake-Consent": "explicit"}
    out = client.post(
        f"/api/v1/grievance-drafts/{draft['id']}/structured-intake",
        headers=headers,
        json={"expected_version": 1},
    ).json()
    assert calls == {"openai": 1, "groq": 1}
    assert out["advisory"]["provider"] == "groq_intake"
    assert out["advisory"]["summary"] == "Groq fallback summary"


def test_structured_intake_http(auth_context):  # noqa: F811
    calls = []

    def fake(request):
        data = json.loads(request.content)
        projection = json.loads(data["messages"][1]["content"])
        assert projection["language"] == "en"
        assert projection["issue"] == "water_service"
        assert "Fictional water issue" not in request.content.decode()
        calls.append(projection)
        field = next(iter(projection["missing"]), "incident_date")
        result = dict(
            summary="Structured fictional summary",
            issue="water_service",
            missing=list(projection["missing"]),
            category=None,
            department=None,
            clarification_field=field,
            clarification="Please share the taluka.",
            reason="insufficient_information",
        )
        return reply(
            {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(result)}}]}
        )

    client, _engine = auth_context
    client.app.state.intake_provider = provider(fake)
    owner = citizen(client, "owner")
    draft = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={"complaint_text": "Fictional water issue", "language": "en"},
    ).json()
    elig = client.get(
        f"/api/v1/grievance-drafts/{draft['id']}/structured-intake/eligibility?version=1",
        headers=owner,
    ).json()
    assert elig == {"fixture_only": True, "provider_available": True, "eligible": True}
    assert (
        client.post(
            f"/api/v1/grievance-drafts/{draft['id']}/structured-intake",
            headers=owner,
            json={"expected_version": 1},
        ).status_code
        == 403
    )
    headers = owner | {"X-Structured-Intake-Consent": "explicit"}
    response = client.post(
        f"/api/v1/grievance-drafts/{draft['id']}/structured-intake",
        headers=headers,
        json={"expected_version": 1},
    )
    assert response.status_code == 200, response.text
    out = response.json()
    assert out["advisory"]["summary"] == "Structured fictional summary"
    assert out["advisory"]["provider"] == "fictional_transport"
    assert out["draft"]["summary"] == "Structured fictional summary"
    assert out["draft"]["version"] == 2
    assert len(calls) == 1
    other = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={"complaint_text": "Street lights broken in sector nine", "language": "en"},
    ).json()
    blocked = client.get(
        f"/api/v1/grievance-drafts/{other['id']}/structured-intake/eligibility?version=1",
        headers=owner,
    ).json()
    assert blocked["provider_available"] and not blocked["eligible"]
    assert (
        client.post(
            f"/api/v1/grievance-drafts/{other['id']}/structured-intake",
            headers=headers,
            json={"expected_version": 1},
        ).status_code
        == 403
    )
    assert len(calls) == 1


@pytest.mark.parametrize(
    "lang,text",
    [
        ("en", "Fictional water issue"),
        ("hi", "काल्पनिक पानी की समस्या"),
        ("mr", "काल्पनिक पाण्याची समस्या English"),
    ],
)
def test_structured_intake_languages(auth_context, lang, text):  # noqa: F811
    def fake(request):
        projection = json.loads(json.loads(request.content)["messages"][1]["content"])
        assert projection["language"] == lang
        field = next(iter(projection["missing"]), None)
        result = dict(
            summary="Lang summary",
            issue="water_service",
            missing=projection["missing"],
            category=None,
            department=None,
            clarification_field=field,
            clarification="?" if field else None,
            reason="insufficient_information" if field else "matched",
        )
        return reply(
            {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(result)}}]}
        )

    client, _engine = auth_context
    client.app.state.intake_provider = provider(fake)
    owner = citizen(client, "owner")
    draft = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={"complaint_text": text, "language": lang},
    ).json()
    headers = owner | {"X-Structured-Intake-Consent": "explicit"}
    assert (
        client.post(
            f"/api/v1/grievance-drafts/{draft['id']}/structured-intake",
            headers=headers,
            json={"expected_version": 1},
        ).json()["advisory"]["summary"]
        == "Lang summary"
    )