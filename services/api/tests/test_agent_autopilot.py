"""The automated desk may open an investigation, never finish one."""

from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from test_casework import grant, send
from test_casework import lab as lab

from app.models import Category, Grievance, GrievanceDraft, User
from app.models.casework import CaseDecision
from app.services import agent_autopilot as pilot
from app.services import casework


def prepare(s):
    grant(s, casework.INITIAL)
    with Session(s.db) as db, db.begin():
        db.get(User, s.actor).email = pilot.DUTY_EMAIL
        category = db.get(Category, s.cat)
        category.is_sensitive = category.is_identity_hiding = False
        row = db.get(Grievance, s.gid)
        row.sensitive_snapshot = row.identity_hiding_snapshot = False
        row.category_id = category.id
        draft = db.get(GrievanceDraft, row.source_draft_id)
        draft.classification_state = "classified"
        draft.proposed_category_id = category.id
        draft.human_review_required = False
    return sessionmaker(s.db, expire_on_commit=False)


def test_assigned_investigation_waits_for_officer_and_citizen(lab):
    sessions = prepare(lab)
    for _ in range(2):
        pilot.progress_case(sessions, lab.gid, str(uuid4()), 1)
    with sessions() as db:
        row = db.get(Grievance, lab.gid)
        assert (row.status, row.version) == ("in_progress", 4)
        decisions = db.scalars(select(CaseDecision).order_by(CaseDecision.version)).all()
        assert [(d.action, d.assignee_id) for d in decisions] == [
            ("route", None),
            ("assign", lab.actor),
            ("start", None),
        ]
    assert send(lab, "resolve", 4, note="Fictional investigation completed").status_code == 200
    pilot.progress_case(sessions, lab.gid, str(uuid4()), 1)
    with sessions() as db:
        assert db.get(Grievance, lab.gid).status == "resolved"
        resolution = casework.latest(db, lab.gid, "resolve").id
    assert send(lab, "accept", 5, resolution=resolution).json()["status"] == "closed"


def test_unclassified_and_protected_stay_in_review(lab):
    pilot.progress_case(sessionmaker(lab.db), lab.gid, str(uuid4()), 1)
    sessions = prepare(lab)
    with sessions.begin() as db:
        db.get(Category, lab.cat).is_sensitive = True
    pilot.progress_case(sessions, lab.gid, str(uuid4()), 1)
    with sessions() as db:
        assert db.get(Grievance, lab.gid).status == "awaiting_human_review"
        assert not db.scalar(select(CaseDecision.id))


def test_failed_start_rolls_back_all_steps(lab, monkeypatch):
    sessions = prepare(lab)
    original = casework.apply_locked

    def fail_start(db, actor, gid, dep, cmd, *args, **kwargs):
        if cmd.action == "start":
            raise RuntimeError("test interruption")
        return original(db, actor, gid, dep, cmd, *args, **kwargs)

    monkeypatch.setattr(casework, "apply_locked", fail_start)
    with pytest.raises(RuntimeError, match="test interruption"):
        pilot.progress_case(sessions, lab.gid, str(uuid4()), 1)
    with sessions() as db:
        assert db.get(Grievance, lab.gid).version == 1
        assert not db.scalar(select(CaseDecision.id))


def test_human_routing_starts_authorized_duty_work(lab, monkeypatch):
    sessions = prepare(lab)
    monkeypatch.setenv("SAMADHAN_OFFICER_LAB", "fixture")
    monkeypatch.setenv("SAMADHAN_AGENT_AUTOPILOT", "approved")
    response = send(lab, "route", 1, category=lab.cat, note="Verified routing")
    assert response.status_code == 200
    with sessions() as db:
        row = db.get(Grievance, lab.gid)
        assert (row.status, row.version) == ("in_progress", 4)
        assert casework.latest(db, lab.gid, "assign").assignee_id == lab.actor
