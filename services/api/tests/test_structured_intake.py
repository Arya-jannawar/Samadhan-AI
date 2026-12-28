"""Bounded structured-intake routes; only reviewed fictional fixtures reach the provider."""

import json

import httpx
import pytest
from test_draft_api import citizen
from test_voice_actions import provider, reply

from app.services.intake_provider import FallbackIntakeProvider, OpenAIIntakeProvider
from app.services.voice_provider import GroqIntakeProvider


@pytest.fixture
def structured_context(auth_context):
    from app.api.v1.grievance_drafts import structured_router

    client, engine = auth_context
    client.app.include_router(structured_router, prefix="/api/v1")
    return client, engine


def approve_test_policy(engine, draft_id):
    from sqlalchemy.orm import Session

    from app.models import Category, Department, GrievanceDraft

    with Session(engine) as db, db.begin():
        dept = Department(external_id="test-water", name="Fictional water department")
        db.add(dept)
        db.flush()
        category = Category(
            external_id="test-supply",
            name="Water service",
            responsible_department_id=dept.id,
            is_sensitive=False,
            is_identity_hiding=False,
        )
        db.add(category)
        db.flush()
        row = db.get(GrievanceDraft, draft_id)
        row.proposed_category_id = category.id
        row.classification_state = "classified"
        row.human_review_required = False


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


def test_openai_intake_http(structured_context):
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

    client, _engine = structured_context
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
    endpoint = f"/api/v1/grievance-drafts/{draft['id']}/structured-intake"
    assert (
        client.post(
            endpoint,
            headers=owner | {"X-Structured-Intake-Consent": "explicit"},
            json={"expected_version": 1},
        ).status_code
        == 403
    )
    approve_test_policy(_engine, draft["id"])
    headers = owner | {"X-Structured-Intake-Consent": "explicit"}
    out = client.post(
        f"/api/v1/grievance-drafts/{draft['id']}/structured-intake",
        headers=headers,
        json={"expected_version": 1},
    ).json()
    assert out["advisory"]["provider"] == "openai_intake"
    assert out["advisory"]["summary"] == "OpenAI summary"


def test_intake_fallback_to_groq(structured_context):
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
    fallback = GroqIntakeProvider(
        credential=SecretStr("fictional"), transport=httpx.MockTransport(groq_ok)
    )
    client, _engine = structured_context
    client.app.state.intake_provider = FallbackIntakeProvider(primary, fallback)
    owner = citizen(client, "owner")
    draft = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={"complaint_text": "Fictional water issue", "language": "en"},
    ).json()
    endpoint = f"/api/v1/grievance-drafts/{draft['id']}/structured-intake"
    assert (
        client.post(
            endpoint,
            headers=owner | {"X-Structured-Intake-Consent": "explicit"},
            json={"expected_version": 1},
        ).status_code
        == 403
    )
    approve_test_policy(_engine, draft["id"])
    headers = owner | {"X-Structured-Intake-Consent": "explicit"}
    out = client.post(
        f"/api/v1/grievance-drafts/{draft['id']}/structured-intake",
        headers=headers,
        json={"expected_version": 1},
    ).json()
    assert calls == {"openai": 1, "groq": 1}
    assert out["advisory"]["provider"] == "groq_intake"
    assert out["advisory"]["summary"] == "Groq fallback summary"


def test_structured_intake_http(structured_context):  # noqa: F811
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

    client, _engine = structured_context
    client.app.state.intake_provider = provider(fake)
    owner = citizen(client, "owner")
    draft = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={"complaint_text": "Fictional water issue", "language": "en"},
    ).json()
    path = f"/api/v1/grievance-drafts/{draft['id']}/structured-intake"
    assert not client.get(path + "/eligibility?version=1", headers=owner).json()["eligible"]
    assert (
        client.post(
            path,
            headers=owner | {"X-Structured-Intake-Consent": "explicit"},
            json={"expected_version": 1},
        ).status_code
        == 403
    )
    assert not calls
    approve_test_policy(_engine, draft["id"])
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
def test_structured_intake_languages(structured_context, lang, text):  # noqa: F811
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

    client, _engine = structured_context
    client.app.state.intake_provider = provider(fake)
    owner = citizen(client, "owner")
    draft = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={"complaint_text": text, "language": lang},
    ).json()
    endpoint = f"/api/v1/grievance-drafts/{draft['id']}/structured-intake"
    assert (
        client.post(
            endpoint,
            headers=owner | {"X-Structured-Intake-Consent": "explicit"},
            json={"expected_version": 1},
        ).status_code
        == 403
    )
    approve_test_policy(_engine, draft["id"])
    headers = owner | {"X-Structured-Intake-Consent": "explicit"}
    assert (
        client.post(
            f"/api/v1/grievance-drafts/{draft['id']}/structured-intake",
            headers=headers,
            json={"expected_version": 1},
        ).json()["advisory"]["summary"]
        == "Lang summary"
    )
