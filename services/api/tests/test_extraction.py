"""Fictional multilingual extraction; no external services are used."""

import pytest
from pydantic import ValidationError
from test_draft_api import citizen

from app.schemas.extraction import ExtractionResult

BASE = "/api/v1/grievance-drafts"


@pytest.mark.parametrize(
    "language,text",
    [
        ("en", "Fictional issue began sometime"),
        ("hi", "काल्पनिक समस्या"),
        ("mr", "काल्पनिक समस्या mixed English"),
    ],
)
def test_local_extraction_preserves_unknowns_and_ownership(
    auth_context, language, text, monkeypatch
):
    client, _ = auth_context
    owner = citizen(client, "owner")
    other = citizen(client, "other")
    import socket

    monkeypatch.setattr(
        socket.socket, "connect", lambda *args: pytest.fail("network call attempted")
    )
    created = client.post(
        BASE,
        headers=owner,
        json={"complaint_text": text, "language": language, "locality": "Fictional area"},
    ).json()
    path = f"{BASE}/{created['id']}/analyze"
    assert client.post(path, headers=other, json={"expected_version": 1}).status_code == 404
    result = client.post(path, headers=owner, json={"expected_version": 1})
    assert result.status_code == 200
    data = result.json()
    assert data["draft"]["complaint_text"] == text and data["draft"]["version"] == 2
    assert data["extraction"]["problem_description"] == text
    assert data["extraction"]["problem_provenance"] == "citizen_verbatim"
    assert data["extraction"]["reported_locality"] == "Fictional area"
    assert data["extraction"]["summary"] is None and data["extraction"]["incident_date"] is None
    assert data["extraction"]["uncertain"] is True
    assert client.post(path, headers=owner, json={"expected_version": 1}).status_code == 409


def test_invalid_extraction_output_is_rejected():
    with pytest.raises(ValidationError):
        ExtractionResult.model_validate(
            {
                "problem_description": "Fictional complaint",
                "reported_locality": None,
                "reported_taluka": None,
                "missing_information": [],
                "confidence": 0.99,
            }
        )
