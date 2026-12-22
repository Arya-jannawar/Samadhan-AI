"""Fictional citizen clarification edits in isolated migrated databases."""

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from test_draft_api import citizen

from app.models import AuditEvent, Category, ClarificationAnswer, Department, GrievanceDraft

BASE = "/api/v1/grievance-drafts"


@pytest.mark.parametrize("field", ["locality", "taluka"])
def test_edit_and_clear_answer_reconciles_preview_and_questions(auth_context, field):
    client, engine = auth_context
    owner = citizen(client, "owner")
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional complaint", "language": "en"}
    ).json()
    path = f"{BASE}/{draft['id']}"
    questions = client.get(path + "/clarifications", headers=owner).json()
    ids = {q["question_type"]: q["id"] for q in questions}
    answered = client.post(
        path + f"/clarifications/{ids[field]}/answer",
        headers=owner,
        json={"expected_version": 1, "unknown": False, "answer": "Fictional old area"},
    )
    assert answered.status_code == 200
    unknown = client.post(
        path + f"/clarifications/{ids['onset']}/answer",
        headers=owner,
        json={"expected_version": 2, "unknown": True},
    )
    assert unknown.status_code == 200
    old_preview = client.get(path + "/preview", headers=owner).json()
    edit = client.patch(
        path, headers=owner, json={"expected_version": 3, field: "Fictional new area"}
    )
    assert edit.status_code == 200
    stale = client.post(
        path + "/confirm",
        headers=owner,
        json={
            "expected_version": 3,
            "confirmed": True,
            "preview_token": old_preview["preview_token"],
        },
    )
    assert stale.status_code == 409
    assert (
        client.patch(
            path, headers=owner, json={"expected_version": 3, field: "Stale value"}
        ).status_code
        == 409
    )
    preview = client.get(path + "/preview", headers=owner).json()
    assert preview["draft"][field] == "Fictional new area"
    assert all(a["answer"] != "Fictional old area" for a in preview["clarification_answers"])
    assert any(
        a["question_type"] == "onset" and a["is_unknown"] for a in preview["clarification_answers"]
    )
    clear = client.patch(path, headers=owner, json={"expected_version": 4, field: None})
    assert clear.status_code == 200
    assert field in {
        q["question_type"] for q in client.get(path + "/clarifications", headers=owner).json()
    }
    new_question = next(
        q
        for q in client.get(path + "/clarifications", headers=owner).json()
        if q["question_type"] == field
    )
    reanswer = client.post(
        path + f"/clarifications/{new_question['id']}/answer",
        headers=owner,
        json={"expected_version": 5, "unknown": False, "answer": "Fictional corrected area"},
    )
    assert reanswer.status_code == 200
    final_preview = client.get(path + "/preview", headers=owner).json()
    assert final_preview["draft"][field] == "Fictional corrected area"
    assert any(
        a["question_type"] == field and a["answer"] == "Fictional corrected area"
        for a in final_preview["clarification_answers"]
    )
    assert all(a["answer"] != "Fictional old area" for a in final_preview["clarification_answers"])
    confirmation = client.post(
        path + "/confirm",
        headers=owner,
        json={
            "expected_version": 6,
            "confirmed": True,
            "preview_token": final_preview["preview_token"],
        },
    )
    assert (
        confirmation.status_code == 200 and confirmation.json()[field] == "Fictional corrected area"
    )
    with Session(engine) as db:
        history = list(
            db.scalars(
                select(ClarificationAnswer).where(
                    ClarificationAnswer.draft_id == draft["id"],
                    ClarificationAnswer.question_type == field,
                )
            )
        )
        assert len(history) == 2
        assert sum(answer.superseded_at is None for answer in history) == 1
        assert any(
            answer.answer == "Fictional old area" and answer.superseded_at is not None
            for answer in history
        )


@pytest.mark.parametrize("field", ["locality", "taluka"])
def test_explicit_unknown_survives_unrelated_edit_but_can_be_cleared(auth_context, field):
    client, engine = auth_context
    owner = citizen(client, "owner")
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional complaint", "language": "en"}
    ).json()
    path = f"{BASE}/{draft['id']}"
    question = next(
        q
        for q in client.get(path + "/clarifications", headers=owner).json()
        if q["question_type"] == field
    )
    assert (
        client.post(
            path + f"/clarifications/{question['id']}/answer",
            headers=owner,
            json={"expected_version": 1, "unknown": True},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            path, headers=owner, json={"expected_version": 2, "language": "hi"}
        ).status_code
        == 200
    )
    preview = client.get(path + "/preview", headers=owner).json()
    assert any(
        a["question_type"] == field and a["is_unknown"] for a in preview["clarification_answers"]
    )
    assert field not in {
        q["question_type"] for q in client.get(path + "/clarifications", headers=owner).json()
    }
    assert (
        client.patch(path, headers=owner, json={"expected_version": 3, field: None}).status_code
        == 200
    )
    assert field in {
        q["question_type"] for q in client.get(path + "/clarifications", headers=owner).json()
    }
    with Session(engine) as db:
        row = db.scalar(
            select(ClarificationAnswer).where(
                ClarificationAnswer.draft_id == draft["id"],
                ClarificationAnswer.question_type == field,
            )
        )
        assert row.is_unknown and row.superseded_at is not None


def test_owner_isolation_and_audit_failure_roll_back_reconciliation(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    other = citizen(client, "other")
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional complaint", "language": "en"}
    ).json()
    path = f"{BASE}/{draft['id']}"
    question = next(
        q
        for q in client.get(path + "/clarifications", headers=owner).json()
        if q["question_type"] == "locality"
    )
    assert (
        client.post(
            path + f"/clarifications/{question['id']}/answer",
            headers=owner,
            json={"expected_version": 1, "unknown": False, "answer": "Fictional old area"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            path, headers=other, json={"expected_version": 2, "locality": "Fictional other area"}
        ).status_code
        == 404
    )

    def fail_audit(*args):
        raise RuntimeError("Fictional audit failure")

    event.listen(AuditEvent, "before_insert", fail_audit)
    try:
        assert (
            client.patch(
                path, headers=owner, json={"expected_version": 2, "locality": "Fictional new area"}
            ).status_code
            == 500
        )
    finally:
        event.remove(AuditEvent, "before_insert", fail_audit)
    with Session(engine) as db:
        stored = db.get(GrievanceDraft, draft["id"])
        answer = db.scalar(
            select(ClarificationAnswer).where(ClarificationAnswer.draft_id == draft["id"])
        )
        assert stored.version == 2 and stored.locality == "Fictional old area"
        assert answer.superseded_at is None and answer.answer == "Fictional old area"


def test_relevant_edit_invalidates_proposed_classification(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    with Session(engine) as db:
        department = Department(external_id="fictional-dept", name="Fictional", source_payload={})
        db.add(department)
        db.flush()
        db.add(
            Category(
                external_id="fictional-cat",
                name="Fictional topic",
                responsible_department_id=department.id,
                source_payload={},
            )
        )
        db.commit()
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional topic", "language": "en"}
    ).json()
    path = f"{BASE}/{draft['id']}"
    question = next(
        q
        for q in client.get(path + "/clarifications", headers=owner).json()
        if q["question_type"] == "locality"
    )
    assert (
        client.post(
            path + f"/clarifications/{question['id']}/answer",
            headers=owner,
            json={"expected_version": 1, "unknown": False, "answer": "Fictional old area"},
        ).status_code
        == 200
    )
    analyzed = client.post(path + "/analyze", headers=owner, json={"expected_version": 2})
    assert (
        analyzed.status_code == 200
        and analyzed.json()["draft"]["classification_state"] == "proposed"
    )
    edited = client.patch(
        path, headers=owner, json={"expected_version": 3, "locality": "Fictional new area"}
    )
    assert edited.status_code == 200 and edited.json()["classification_state"] == "unclassified"
    assert edited.json()["human_review_required"] is True and edited.json()["summary"] is None
    with Session(engine) as db:
        assert db.get(GrievanceDraft, draft["id"]).proposed_category_id is None


def test_complaint_edit_supersedes_onset_but_preserves_locality_answer(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    draft = client.post(
        BASE,
        headers=owner,
        json={"complaint_text": "Fictional original complaint", "language": "en"},
    ).json()
    path = f"{BASE}/{draft['id']}"
    ids = {
        question["question_type"]: question["id"]
        for question in client.get(path + "/clarifications", headers=owner).json()
    }
    assert (
        client.post(
            path + f"/clarifications/{ids['locality']}/answer",
            headers=owner,
            json={"expected_version": 1, "unknown": False, "answer": "Fictional area"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            path + f"/clarifications/{ids['onset']}/answer",
            headers=owner,
            json={"expected_version": 2, "unknown": False, "answer": "Fictional onset"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            path,
            headers=owner,
            json={"expected_version": 3, "complaint_text": "Fictional revised complaint"},
        ).status_code
        == 200
    )
    preview = client.get(path + "/preview", headers=owner).json()
    assert any(
        item["question_type"] == "locality" and item["answer"] == "Fictional area"
        for item in preview["clarification_answers"]
    )
    assert all(item["question_type"] != "onset" for item in preview["clarification_answers"])
    assert "onset" in {
        question["question_type"]
        for question in client.get(path + "/clarifications", headers=owner).json()
    }
    with Session(engine) as db:
        onset = db.scalar(
            select(ClarificationAnswer).where(
                ClarificationAnswer.draft_id == draft["id"],
                ClarificationAnswer.question_type == "onset",
            )
        )
        assert onset.answer == "Fictional onset" and onset.superseded_at is not None


@pytest.mark.parametrize("field", ["locality", "taluka"])
def test_direct_clear_supersedes_active_answer_and_reopens_question(auth_context, field):
    client, engine = auth_context
    owner = citizen(client, "owner")
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional complaint", "language": "en"}
    ).json()
    path = f"{BASE}/{draft['id']}"
    question = next(
        q
        for q in client.get(path + "/clarifications", headers=owner).json()
        if q["question_type"] == field
    )
    assert (
        client.post(
            path + f"/clarifications/{question['id']}/answer",
            headers=owner,
            json={"expected_version": 1, "unknown": False, "answer": "Fictional area"},
        ).status_code
        == 200
    )
    assert (
        client.patch(path, headers=owner, json={"expected_version": 2, field: None}).status_code
        == 200
    )
    assert field in {
        q["question_type"] for q in client.get(path + "/clarifications", headers=owner).json()
    }
    preview = client.get(path + "/preview", headers=owner).json()
    assert all(a["question_type"] != field for a in preview["clarification_answers"])
    with Session(engine) as db:
        row = db.scalar(
            select(ClarificationAnswer).where(
                ClarificationAnswer.draft_id == draft["id"],
                ClarificationAnswer.question_type == field,
            )
        )
        assert row.answer == "Fictional area" and row.superseded_at is not None


def test_unchanged_location_preserves_current_answer(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional complaint", "language": "en"}
    ).json()
    path = f"{BASE}/{draft['id']}"
    question = next(
        q
        for q in client.get(path + "/clarifications", headers=owner).json()
        if q["question_type"] == "locality"
    )
    assert (
        client.post(
            path + f"/clarifications/{question['id']}/answer",
            headers=owner,
            json={"expected_version": 1, "unknown": False, "answer": "Fictional area"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            path, headers=owner, json={"expected_version": 2, "locality": "Fictional area"}
        ).status_code
        == 200
    )
    preview = client.get(path + "/preview", headers=owner).json()
    assert any(
        a["question_type"] == "locality" and a["answer"] == "Fictional area"
        for a in preview["clarification_answers"]
    )
    with Session(engine) as db:
        row = db.scalar(
            select(ClarificationAnswer).where(
                ClarificationAnswer.draft_id == draft["id"],
                ClarificationAnswer.question_type == "locality",
            )
        )
        assert row.superseded_at is None
