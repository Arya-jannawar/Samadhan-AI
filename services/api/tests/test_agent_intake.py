"""Conversational agent intake for citizen drafts."""

import json

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_draft_api import BASE, citizen
from test_voice_actions import reply
from uuid import uuid4

from app.api.v1.agent_intake import router as agent_intake_router
from app.api.v1.auth import auth_settings
from app.schemas.agent_intake import AgentTurnRequest
from app.services.agent_intake import agent_turn
from app.services.intake_provider import FallbackIntakeProvider, OpenAIIntakeProvider
from app.models import User


@pytest.fixture
def agent_context(auth_context, monkeypatch):
    monkeypatch.setenv("SAMADHAN_AGENT_INTAKE", "approved")
    monkeypatch.setenv("OPENAI_API_KEY", "fictional")
    client, engine = auth_context
    client.app.include_router(agent_intake_router, prefix="/api/v1")
    return client, engine


def _agent_projection(*, ready=False, message="Which locality?", locality=None, taluka=None):
    return {
        "assistant_message": message,
        "locality": locality,
        "taluka": taluka,
        "urgency": "medium",
        "ready_for_analysis": ready,
        "model_confidence": 0.88,
    }


def test_agent_gate(monkeypatch):
    from app.services.agent_intake_llm import agent_intake_approved

    monkeypatch.delenv("SAMADHAN_AGENT_INTAKE", raising=False)
    assert not agent_intake_approved()


def test_agent_turn_questions_then_analyzes(agent_context):
    calls = {"n": 0}

    def fake(request):
        assert "api.openai.com" in str(request.url)
        calls["n"] += 1
        if calls["n"] == 1:
            body = _agent_projection(message="Which area is affected?")
        else:
            body = _agent_projection(
                ready=True,
                locality="MG Road",
                taluka="Pune City",
                message="Thank you. I will prepare your draft for review.",
            )
        return reply(
            {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(body)}}]}
        )

    client, engine = agent_context
    transport = httpx.MockTransport(fake)
    client.app.state.intake_provider = FallbackIntakeProvider(
        OpenAIIntakeProvider(credential=SecretStr("fictional"), transport=transport),
        None,
    )
    owner = citizen(client, "agent-citizen")
    draft = client.post(
        BASE,
        headers=owner,
        json={"complaint_text": "Water supply stopped in my locality.", "language": "en"},
    ).json()
    elig = client.get(
        f"{BASE}/{draft['id']}/agent/eligibility?version=1",
        headers=owner,
    )
    assert elig.status_code == 200
    assert elig.json()["eligible"] is True
    settings = client.app.dependency_overrides[auth_settings]()
    provider = client.app.state.intake_provider
    with Session(engine, expire_on_commit=False) as lookup:
        user_id = str(lookup.scalar(select(User).where(User.email == "agent-citizen@example.com")).id)
    with Session(engine, expire_on_commit=False) as session:
        first_body = agent_turn(
            session,
            user_id,
            draft["id"],
            AgentTurnRequest(expected_version=1, history=[]),
            provider,
            settings=settings,
            correlation_id=str(uuid4()),
        )
    assert first_body.status == "questioning"
    assert "area" in first_body.assistant_message.lower()
    with Session(engine, expire_on_commit=False) as session:
        second_body = agent_turn(
            session,
            user_id,
            draft["id"],
            AgentTurnRequest(
                expected_version=first_body.draft.version,
                citizen_message="MG Road, Pune City",
                history=[{"role": "assistant", "content": first_body.assistant_message}],
            ),
            provider,
            settings=settings,
            correlation_id=str(uuid4()),
        )
    assert second_body.status == "ready_for_preview"
    assert second_body.preview is not None
    assert second_body.draft.locality == "MG Road"
    assert second_body.analysis is not None