"""Fictional multilingual clarification flows in isolated databases."""

import pytest
from test_draft_api import citizen

BASE = "/api/v1/grievance-drafts"


@pytest.mark.parametrize("language", ["en", "hi", "mr"])
def test_optional_questions_unknown_and_resumption(auth_context, language):
    client, _ = auth_context
    owner = citizen(client, "owner")
    other = citizen(client, "other")
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional complaint", "language": language}
    ).json()
    path = f"{BASE}/{draft['id']}/clarifications"
    questions = client.get(path, headers=owner)
    assert questions.status_code == 200 and len(questions.json()) == 3
    assert all(not question["required"] for question in questions.json())
    ids = {q["question_type"]: q["id"] for q in questions.json()}
    assert client.get(path, headers=other).status_code == 404
    assert (
        client.post(
            path + f"/{ids['locality']}/answer",
            headers=other,
            json={"expected_version": 1, "unknown": True},
        ).status_code
        == 404
    )
    first = client.post(
        path + f"/{ids['locality']}/answer",
        headers=owner,
        json={"expected_version": 1, "unknown": True},
    )
    assert first.status_code == 200 and first.json()["state"] == "awaiting_clarification"
    assert "locality" not in {q["question_type"] for q in client.get(path, headers=owner).json()}
    assert (
        client.post(
            path + f"/{ids['locality']}/answer",
            headers=owner,
            json={"expected_version": 2, "unknown": True},
        ).status_code
        == 404
    )
    assert (
        client.post(
            path + f"/{ids['taluka']}/answer",
            headers=owner,
            json={"expected_version": 1, "unknown": True},
        ).status_code
        == 409
    )
    second = client.post(
        path + f"/{ids['taluka']}/answer",
        headers=owner,
        json={"expected_version": 2, "unknown": False, "answer": "Fictional taluka"},
    )
    assert second.status_code == 200 and second.json()["taluka"] == "Fictional taluka"
    third = client.post(
        path + f"/{ids['onset']}/answer",
        headers=owner,
        json={"expected_version": 3, "unknown": True},
    )
    assert third.status_code == 200 and third.json()["state"] == "awaiting_citizen_confirmation"
    assert client.get(path, headers=owner).json() == []


def test_invalid_question_answer_and_state(auth_context):
    client, _ = auth_context
    owner = citizen(client, "owner")
    draft = client.post(
        BASE,
        headers=owner,
        json={"complaint_text": "Fictional", "language": "en", "locality": "Already supplied"},
    ).json()
    path = f"{BASE}/{draft['id']}/clarifications"
    ids = {q["question_type"]: q["id"] for q in client.get(path, headers=owner).json()}
    assert "locality" not in ids
    another = client.post(
        BASE,
        headers=owner,
        json={"complaint_text": "Another fictional complaint", "language": "en"},
    ).json()
    other_questions = client.get(f"{BASE}/{another['id']}/clarifications", headers=owner).json()
    foreign_id = next(q["id"] for q in other_questions if q["question_type"] == "taluka")
    assert (
        client.post(
            path + f"/{foreign_id}/answer",
            headers=owner,
            json={"expected_version": 1, "unknown": True},
        ).status_code
        == 404
    )
    assert (
        client.post(
            path + "/invalid/answer", headers=owner, json={"expected_version": 1, "unknown": True}
        ).status_code
        == 404
    )
    assert (
        client.post(
            path + f"/{ids['taluka']}/answer",
            headers=owner,
            json={"expected_version": 1, "unknown": False, "answer": "  "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{BASE}/{draft['id']}/abandon", headers=owner, json={"expected_version": 1}
        ).status_code
        == 200
    )
    assert client.get(path, headers=owner).status_code == 409
