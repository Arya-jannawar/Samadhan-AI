"""Fictional categories and actors only; no official data."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_draft_api import citizen

from app.models import Category, Department, Grievance, GrievanceDraft, User
from app.services.classification import classify_local
from app.services.grievance_resource import load_authorizable_grievance, load_owned_grievance

BASE = "/api/v1/grievance-drafts"


@pytest.mark.parametrize("sensitive", [True, False, None])
@pytest.mark.parametrize("identity", [True, False, None])
def test_candidate_policy_flags_always_require_review(auth_context, sensitive, identity):
    _, engine = auth_context
    with Session(engine) as db:
        department = Department(external_id="fictional-d", name="Fictional", source_payload={})
        db.add(department)
        db.flush()
        category = Category(
            external_id="fictional-c",
            name="Fictional water",
            responsible_department_id=department.id,
            is_sensitive=sensitive,
            is_identity_hiding=identity,
            source_payload={},
        )
        db.add(category)
        db.flush()
        result = classify_local(db, "Fictional water needs attention")
        assert result.state == "proposed" and result.candidate_category_id == category.id
        assert result.recommended_department_id == department.id and result.human_review_required
        assert (result.privacy_reason == "category_policy_allows_minimised_processing") is (
            sensitive is False and identity is False
        )


def test_unknown_ambiguous_and_stale_classification(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    with Session(engine) as db:
        assert classify_local(db, "Fictional water").state == "unclassified"
        department = Department(external_id="fictional-d", name="Fictional", source_payload={})
        db.add(department)
        db.flush()
        db.add(
            Category(
                external_id="fictional-c1",
                name="Fictional water",
                responsible_department_id=department.id,
                source_payload={},
            )
        )
        db.commit()
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional water issue", "language": "en"}
    ).json()
    result = client.post(
        f"{BASE}/{draft['id']}/analyze", headers=owner, json={"expected_version": 1}
    )
    assert result.status_code == 200 and result.json()["classification"]["state"] == "proposed"
    assert result.json()["draft"]["human_review_required"] is True
    edited = client.patch(
        f"{BASE}/{draft['id']}",
        headers=owner,
        json={"expected_version": 2, "complaint_text": "Another fictional issue"},
    )
    assert edited.status_code == 200 and edited.json()["classification_state"] == "unclassified"
    with Session(engine) as db:
        assert db.get(GrievanceDraft, draft["id"]).proposed_category_id is None
        department = db.scalar(select(Department))
        db.add(
            Category(
                external_id="fictional-c2",
                name="Fictional water",
                responsible_department_id=department.id,
                source_payload={},
            )
        )
        db.flush()
        assert classify_local(db, "Fictional water").reason == "ambiguous"


def test_unrouted_confirmed_grievance_only_accessible_to_authorized_owner(auth_context):
    client, engine = auth_context
    citizen(client, "owner")
    citizen(client, "other")
    with Session(engine) as db:
        owner = db.scalar(select(User).where(User.email == "owner@example.com"))
        other = db.scalar(select(User).where(User.email == "other@example.com"))
        draft = GrievanceDraft(
            owner_id=owner.id,
            complaint_text="Fictional",
            language="en",
            state="confirmed",
            confirmed_by_id=owner.id,
            confirmed_at=datetime.now(UTC),
        )
        db.add(draft)
        db.flush()
        grievance = Grievance(
            reference="FICTIONAL-UNROUTED",
            source_draft_id=draft.id,
            owner_id=owner.id,
            complaint_text="Fictional",
            language="en",
            status="awaiting_human_review",
        )
        db.add(grievance)
        db.flush()
        assert load_authorizable_grievance(db, grievance.id) is None
        assert load_owned_grievance(db, owner.id, grievance.id) is grievance
        assert load_owned_grievance(db, other.id, grievance.id) is None
        owner.is_active = False
        db.flush()
        assert load_owned_grievance(db, owner.id, grievance.id) is None
