"""Offline protocol, scoping and metric checks. All transport replies are intercepted."""

import hashlib
import io
import json
import wave

import httpx
import pytest
from pydantic import ValidationError
from services.api.benchmarks.local_model_pilot import MODEL, Permit, Roster, intake, transcribe
from services.api.benchmarks.paired_intake import Label, Prediction, compare


def digest(data):
    return hashlib.sha256(data).hexdigest()


def permit(task, data, language="en"):
    return Permit(
        task=task,
        digest=digest(data),
        language=language,
        fictional=True,
        privacy_review="verified_ordinary",
        consent="local_model_scoring",
    )


def test_protected_roster():
    entry = permit("intake", b"fixture").model_dump()
    packet = json.dumps({"permits": [entry]}).encode()
    assert len(Roster.load_verified(packet, digest(packet)).permits) == 1
    with pytest.raises(ValueError):
        Roster.load_verified(packet, digest(b"changed"))
    for change in ({"privacy_review": "unknown"}, {"consent": "external"}, {"fictional": False}):
        with pytest.raises(ValidationError):
            Permit(**(entry | change))
    duplicate = json.dumps({"permits": [entry, entry]}).encode()
    with pytest.raises(ValueError):
        Roster.load_verified(duplicate, digest(duplicate))


@pytest.mark.parametrize("language", ["en", "hi", "mr", "mixed"])
def test_grounded_advisory(language):
    statement = "Pipe near Park Gate"
    scope = permit("intake", statement.encode(), language)

    def handler(req):
        assert req.url.host == "127.0.0.1" and req.url.port == 18291
        prompt = json.loads(json.loads(req.content)["messages"][1]["content"])
        assert prompt["grievance"] == statement and prompt["language"] == language
        output = dict(
            category="C003", description="Pipe", location="Park Gate", onset=None, clarify="onset"
        )
        return httpx.Response(
            200,
            json={
                "model": MODEL,
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(output)}}],
            },
        )

    transport = httpx.MockTransport(handler)
    parsed, dept = intake(scope, statement, {"C003": ("Leak", "D002")}, transport=transport)
    assert (parsed.clarify, dept) == ("onset", "D002")
    with pytest.raises(ValueError, match="scope"):
        intake(scope, "Other input", {}, transport=transport)


@pytest.mark.parametrize(
    "change",
    [
        {"category": "C999"},
        {"location": "Nowhere"},
        {"onset": "Yesterday"},
        {"decision": "resolved"},
    ],
)
def test_unsupported_output_abstains(change):
    raw = "Pipe"
    output = (
        dict(category=None, description=raw, location=None, onset=None, clarify="onset") | change
    )
    response = {
        "model": MODEL,
        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(output)}}],
    }
    with pytest.raises(ValueError, match="abstained"):
        intake(
            permit("intake", raw.encode()),
            raw,
            {"C003": ("Leak", "D002")},
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=response)),
        )


def test_local_whisper_mixed_language_in_memory():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        wav.writeframes(bytes(128))
    clip = buf.getvalue()

    def handler(req):
        assert req.url.port == 18292 and clip in req.content and b"auto" in req.content
        return httpx.Response(200, json={"text": "  fictional transcript  "})

    assert (
        transcribe(permit("speech", clip, "mixed"), clip, transport=httpx.MockTransport(handler))
        == "fictional transcript"
    )


def test_paired_denominators_and_language_gaps():
    directory = {"C001": "D001"}
    base = dict(
        language="en",
        category="C001",
        department="D001",
        clarify=None,
        reviewers=["r1", "r2"],
        adjudicator=None,
        disputed=False,
        permission="local_model_scoring",
    )
    labels = [Label(**base, case_id=str(i), digest=digest(bytes(i))) for i in range(3)]
    preds = [
        Prediction(
            case_id=label.case_id,
            digest=label.digest,
            status="ok",
            category="C001",
            department="D001",
            clarify=None,
            elapsed_ms=20,
        )
        for label in labels
    ]
    candidate = [
        preds[0],
        preds[1].model_copy(update=dict(category=None, department=None)),
        preds[2].model_copy(update=dict(status="failed", category=None, department=None)),
    ]
    result = compare(labels, preds, candidate, directory)
    measured = result["candidate"]["all"]
    assert measured["accuracy"] == 1 / 3 and measured["abstentions"] == measured["failures"] == 1
    assert measured["covered_accuracy"] == 1 and measured["categories"]["C001"]["recall"] == 1 / 3
    assert (
        result["baseline"]["all"]["accuracy"] == 1 and result["candidate"]["mr"]["accuracy"] is None
    )
    with pytest.raises(ValueError):
        compare(labels, preds, candidate[:-1], directory)
    with pytest.raises(ValueError):
        compare(labels, preds, preds[:2] + [preds[1]], directory)
    with pytest.raises(ValidationError):
        Label(**(base | {"reviewers": ["r1", " R1 "]}), case_id="1", digest=labels[0].digest)


def test_role_of_grounded_span_requires_corresponding_evidence():
    from services.api.benchmarks.local_model_pilot import Proposal, apply_field_policy

    proposal = Proposal(
        category="C003", description="pipe", location="water pipe", onset="leaking.", clarify=None
    )
    fields, withheld = apply_field_policy(proposal, "The water pipe is leaking.")
    assert fields["location"] is fields["onset"] is None
    assert withheld == ["location", "onset"]
    verified = proposal.model_copy(update={"location": "Park Gate", "onset": "2026-12-20"})
    fields, withheld = apply_field_policy(
        verified, "Leak near Park Gate since 2026-12-20", confirmed_locality="Park Gate"
    )
    assert fields["location"] == "Park Gate" and fields["onset"] == "2026-12-20"
    assert not withheld
