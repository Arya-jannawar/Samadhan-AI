"""Reconciliation checks with existing local fixtures and no network transport."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from services.api.benchmarks.phase11 import INVENTORY, report
from services.api.benchmarks.provider_evaluation import speech_case, text_case
from services.api.benchmarks.reviewed_inventory import reviewed_inventory
from services.api.benchmarks.trace_projection import prepare_span
from test_voice_actions import provider, reply

from app.main import create_app
from app.workflow.contracts import Event, ProjectionWithheld


def test_projection_is_metadata_only():
    now = datetime.now(UTC)
    e = Event(
        run=uuid4(),
        correlation=uuid4(),
        node="privacy",
        started=now,
        finished=now,
        handoff="human",
        outcome="waiting",
        retry=0,
    )
    span = prepare_span(e, span_id=b"12345678")["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    assert span["traceId"] == e.run.hex and span["name"] == "privacy"
    assert {a["key"] for a in span["attributes"]} == {
        "workflow.correlation",
        "workflow.handoff",
        "workflow.execution",
        "workflow.outcome",
    }
    with pytest.raises(ValueError):
        prepare_span(e, span_id=bytes(8))


def test_measure_projection_and_redacted_provider_failures():
    def mock(_):
        answer = dict(
            summary="private fixture",
            issue="water_service",
            missing=[],
            category=None,
            department=None,
            clarification_field=None,
            clarification=None,
            reason="insufficient_information",
        )
        return reply(
            {
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer)}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5, "extra": "private fixture"},
            }
        )

    adapter = provider(mock)
    data = text_case(adapter, "en", "Fictional water issue", [], None, None)
    assert data["valid_structure"] and data["abstained"] and data["missing_matches"]
    assert data["usage"] == {
        "prompt_tokens": 12,
        "completion_tokens": 5,
    } and "private fixture" not in repr(data)
    assert data["source"] == "fictional_transport"
    with pytest.raises(ProjectionWithheld):
        text_case(adapter, "en", "outside reviewed inventory", [], None, None)
    result = text_case(
        provider(lambda _: reply({}, 429)), "en", "Fictional water issue", [], None, None
    )
    assert result["failure"] == "rate_limited" and result["usage"] is None


def test_voice_measurement_requires_bound_clip():
    import io
    import wave

    b = io.BytesIO()
    with wave.open(b, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "uncompressed"))
        stream.writeframes(bytes(32))
    audio = b.getvalue()
    args = dict(consent=True, reference="a b", key_phrases=["b"], locality="a")
    adapter = provider(lambda _: reply({"text": "a"}))
    with pytest.raises(ValueError):
        speech_case(adapter, "en", audio, "unapproved", **args)
    result = speech_case(adapter, "en", audio, sha256(audio).hexdigest(), **args)
    assert (
        result["word_errors"] == 1
        and result["fields_present"] == 0
        and result["locality_preserved"]
    )


def test_holdout_refuses_training_leak_and_unapproved_digest(tmp_path):
    path = tmp_path / "manifest.json"
    data = json.loads(INVENTORY.read_text(encoding="utf-8-sig"))
    data.update(domain="reviewed_fictional_holdout")
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="digest"):
        reviewed_inventory(path, "0" * 64, [])
    with pytest.raises(ValueError, match="Ineligible"):
        reviewed_inventory(path, sha256(path.read_bytes()).hexdigest(), [])
    metrics = report()["runs"]["local_sql_lexical_fixture_vectors_clock"]["all"]
    assert metrics["coverage"] == 0.5 and metrics["covered_accuracy"] == 1
    assert metrics["duplicate_false_negative_rate"] == 0


def test_standard_origin_policy():
    with TestClient(create_app()) as client:
        response = client.options(
            "/api/v1/health/live",
            headers={"origin": "https://fictional.invalid", "access-control-request-method": "GET"},
        )
        assert "access-control-allow-origin" not in response.headers
