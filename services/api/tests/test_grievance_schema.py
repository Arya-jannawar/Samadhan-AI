"""Fictional records only; isolated databases, never official data."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import create_db_engine
from app.models import (
    Category,
    Department,
    Grievance,
    GrievanceDraft,
    GrievanceStatusEvent,
    HistoricalGrievance,
    User,
)
from app.services.authorization import authorize
from app.services.grievance_resource import effective_grievance_privacy, load_authorizable_grievance


@pytest.fixture
def session(tmp_path):
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'fictional.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield db
    engine.dispose()


@pytest.fixture
def fictional(session):
    user = User(
        email="fictional@example.invalid", password_hash="fictional-hash", display_name="Fictional"
    )
    department = Department(
        external_id="fictional-dept", name="Fictional department", source_payload={}
    )
    session.add_all([user, department])
    session.flush()
    category = Category(
        external_id="fictional-category",
        name="Fictional category",
        responsible_department_id=department.id,
        is_sensitive=False,
        is_identity_hiding=False,
        source_payload={},
    )
    session.add(category)
    session.flush()
    return user, department, category


def make_draft(user, **values):
    return GrievanceDraft(
        owner_id=user.id, complaint_text="Fictional complaint", language="mr", **values
    )


def confirmed(session, user):
    draft = make_draft(
        user, state="confirmed", confirmed_at=datetime.now(UTC), confirmed_by_id=user.id
    )
    session.add(draft)
    session.flush()
    return draft


def test_draft_defaults_and_relationships(session, fictional):
    user, _, _ = fictional
    draft = make_draft(user)
    session.add(draft)
    session.flush()
    assert draft.owner.id == user.id
    assert (
        draft.state,
        draft.classification_state,
        draft.human_review_required,
        draft.version,
    ) == ("captured", "unclassified", True, 1)
    assert draft.proposed_category_id is None and draft.summary is None
    assert draft.created_at.tzinfo is not None


@pytest.mark.parametrize("language", ["en", "hi", "mr"])
def test_supported_languages(session, fictional, language):
    user, _, _ = fictional
    session.add(GrievanceDraft(owner_id=user.id, complaint_text="Fictional", language=language))
    session.flush()


@pytest.mark.parametrize(
    "values",
    [
        {"language": "zz"},
        {"state": "invalid"},
        {"version": 0},
        {"classification_state": "proposed"},
        {"human_review_required": False},
        {"state": "confirmed", "confirmed_at": datetime.now(UTC)},
        {"state": "captured", "confirmed_at": datetime.now(UTC)},
        {"owner_id": "missing"},
    ],
)
def test_draft_invalid_values_fail(session, fictional, values):
    user, _, _ = fictional
    data = {"owner_id": user.id, "complaint_text": "Fictional", "language": "en"} | values
    session.add(GrievanceDraft(**data))
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_grievance_uniqueness_and_separation(session, fictional):
    user, department, category = fictional
    draft = confirmed(session, user)
    grievance = Grievance(
        reference="FICTIONAL-1",
        source_draft_id=draft.id,
        owner_id=user.id,
        complaint_text="Fictional complaint",
        language="en",
        category_id=category.id,
        department_id=department.id,
        sensitive_snapshot=False,
        identity_hiding_snapshot=False,
        human_review_required=False,
    )
    session.add(grievance)
    session.commit()
    assert grievance.version == 1 and grievance.created_at is not None
    assert session.scalar(select(func.count()).select_from(HistoricalGrievance)) == 0
    session.add(
        Grievance(
            reference="FICTIONAL-2",
            source_draft_id=draft.id,
            owner_id=user.id,
            complaint_text="Fictional",
            language="en",
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()
    session.add(Grievance(reference="FICTIONAL-1"))
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.parametrize(
    "values",
    [
        {"status": "arbitrary"},
        {"owner_id": "missing"},
        {"category_id": "missing"},
        {"department_id": "missing"},
        {"version": 0},
        {"language": "zz"},
        {"human_review_required": False},
        {
            "human_review_required": False,
            "sensitive_snapshot": True,
            "identity_hiding_snapshot": False,
        },
    ],
)
def test_managed_grievance_invalid_values_fail(session, fictional, values):
    user, _, _ = fictional
    draft = confirmed(session, user)
    data = {
        "reference": "FICTIONAL",
        "source_draft_id": draft.id,
        "owner_id": user.id,
        "complaint_text": "Fictional",
        "language": "en",
    } | values
    session.add(Grievance(**data))
    with pytest.raises(IntegrityError):
        session.flush()


def test_authoritative_loader_and_policy_fail_closed(session, fictional):
    user, department, category = fictional
    draft = confirmed(session, user)
    grievance = Grievance(
        reference="FICTIONAL",
        source_draft_id=draft.id,
        owner_id=user.id,
        complaint_text="Fictional complaint",
        language="en",
        category_id=category.id,
        department_id=department.id,
        sensitive_snapshot=False,
        identity_hiding_snapshot=False,
        human_review_required=False,
    )
    legacy = Grievance(reference="FICTIONAL-LEGACY")
    session.add_all([grievance, legacy])
    session.flush()
    assert load_authorizable_grievance(session, legacy.id) is None
    assert load_authorizable_grievance(session, grievance.id) is grievance
    assert not authorize(
        session, user.id, "grievance.read_department", department_id=department.id
    ).allowed
    assert effective_grievance_privacy(session, grievance).external_processing_allowed
    category.is_sensitive = True
    session.flush()
    assert not effective_grievance_privacy(session, grievance).external_processing_allowed
    category.is_sensitive = None
    session.flush()
    assert effective_grievance_privacy(session, grievance).human_review_required
    grievance.department_id = None
    grievance.human_review_required = True
    session.flush()
    assert load_authorizable_grievance(session, grievance.id) is None


def test_resource_loader_rejects_draft_owner_mismatch(session, fictional):
    owner, department, category = fictional
    other = User(email="other@example.invalid", password_hash="fictional", display_name="Other")
    session.add(other)
    session.flush()
    draft = confirmed(session, owner)
    grievance = Grievance(
        reference="FICTIONAL-MISMATCH",
        source_draft_id=draft.id,
        owner_id=other.id,
        complaint_text="Fictional",
        language="en",
        category_id=category.id,
        department_id=department.id,
    )
    session.add(grievance)
    session.flush()
    assert load_authorizable_grievance(session, grievance.id) is None


def test_unknown_and_restricted_snapshots_require_review(session, fictional):
    owner, department, category = fictional
    draft = confirmed(session, owner)
    grievance = Grievance(
        reference="FICTIONAL-REVIEW",
        source_draft_id=draft.id,
        owner_id=owner.id,
        complaint_text="Fictional",
        language="en",
        category_id=category.id,
        department_id=department.id,
    )
    session.add(grievance)
    session.flush()
    assert effective_grievance_privacy(session, grievance).human_review_required
    grievance.sensitive_snapshot = False
    grievance.identity_hiding_snapshot = True
    session.flush()
    assert not effective_grievance_privacy(session, grievance).external_processing_allowed


def test_status_event_validation_utc_and_delete_protection(session, fictional):
    user, _, _ = fictional
    grievance = Grievance(reference="FICTIONAL")
    session.add(grievance)
    session.flush()
    event = GrievanceStatusEvent(
        grievance_id=grievance.id,
        new_status="registered",
        actor_type="HUMAN",
        actor_id=user.id,
        correlation_id=str(uuid4()),
        reason_code="registered",
    )
    session.add(event)
    session.commit()
    session.expire_all()
    assert session.get(GrievanceStatusEvent, event.id).created_at.utcoffset().total_seconds() == 0
    with pytest.raises(ValueError):
        GrievanceStatusEvent(correlation_id="not-a-uuid")
    session.delete(session.get(Grievance, grievance.id))
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()
    assert session.get(GrievanceStatusEvent, event.id) is not None


@pytest.mark.parametrize(
    "values",
    [
        {"new_status": "invalid"},
        {"previous_status": "invalid"},
        {"reason_code": "private text"},
        {"actor_type": "UNKNOWN"},
        {"grievance_id": "missing"},
    ],
)
def test_status_event_invalid_fields_rejected(session, fictional, values):
    user, _, _ = fictional
    grievance = Grievance(reference="FICTIONAL")
    session.add(grievance)
    session.flush()
    data = {
        "grievance_id": grievance.id,
        "new_status": "registered",
        "actor_type": "HUMAN",
        "actor_id": user.id,
        "correlation_id": str(uuid4()),
        "reason_code": "registered",
    } | values
    session.add(GrievanceStatusEvent(**data))
    with pytest.raises(IntegrityError):
        session.flush()
