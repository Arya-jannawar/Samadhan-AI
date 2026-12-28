"""Local fictional service requests and model behavior; no external evaluation inputs."""

from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_casework import lab  # noqa: F401
from test_registration import BASE, confirm

from app.models import AuditEvent, Category, Grievance, GrievanceDraft
from app.services import casework, officer_advisory, routine_receipt


@pytest.fixture
def eligible(request):
    s = request.getfixturevalue("lab")
    s.c.app.state.receipt_service = True
    with Session(s.db) as db, db.begin():
        category = db.get(Category, s.cat)
        category.is_identity_hiding = category.is_sensitive = False
        db.add(
            Category(
                name="Fixture receipt service",
                external_id=routine_receipt.SERVICE,
                responsible_department_id=s.dep,
                is_sensitive=False,
                is_identity_hiding=False,
                source_payload={"auto_resolution_allowed": True},
            )
        )
        g = db.get(Grievance, s.gid)
        g.category_id, g.department_id, g.status = s.cat, s.dep, "routed"
        g.sensitive_snapshot = g.identity_hiding_snapshot = g.human_review_required = False
        g.complaint_text = (
            "The lights failed last night. I am upset and frustrated by repeated delays."
        )
    s.url = s.mine + "/receipt-draft"
    return s


def prepared(s):
    r = s.c.post(s.url, headers=s.owner)
    assert r.status_code == 200, r.text
    draft = r.json()
    preview = s.c.get(f"{BASE}/{draft['id']}/preview", headers=s.owner).json()
    return draft, preview["preview_token"]


def test_policy_gate_marks_sensitive_fail_closed():
    row = SimpleNamespace(
        sensitive_snapshot=True,
        identity_hiding_snapshot=False,
        human_review_required=True,
        category_id="cat",
        department_id="dep",
    )
    cat = SimpleNamespace(
        is_sensitive=True,
        is_identity_hiding=False,
        source_payload={"auto_resolution_allowed": True},
        responsible_department_id="dep",
    )
    gate = casework.policy_gate(row, cat)
    assert gate["reason"] == "restricted_category_policy"
    assert gate["auto_close_forbidden"]
    assert gate["auto_resolution_allowed"] is False
    assert gate["advisory_withheld"]


def test_policy_gate_routine_receipt_candidate():
    row = SimpleNamespace(
        sensitive_snapshot=False,
        identity_hiding_snapshot=False,
        human_review_required=False,
        category_id="cat",
        department_id="dep",
    )
    cat = SimpleNamespace(
        is_sensitive=False,
        is_identity_hiding=False,
        source_payload={"auto_resolution_allowed": True},
        responsible_department_id="dep",
    )
    gate = casework.policy_gate(row, cat)
    assert gate["reason"] == "routine_auto_resolution_candidate"
    assert gate["auto_resolution_allowed"]


def test_catalog_auto_flag_cannot_close_physical_issue():
    row = SimpleNamespace(sensitive_snapshot=False, identity_hiding_snapshot=False, human_review_required=False,
                          category_id="cat",department_id="water")
    category = SimpleNamespace(external_id="C003", is_sensitive=False,is_identity_hiding=False,
                               responsible_department_id="water",source_payload={"auto_resolution_allowed":"True"})
    gate = casework.policy_gate(row,category)
    assert gate["auto_resolution_allowed"] and gate["auto_close_forbidden"] and gate["human_review_required"]
    row.identity_hiding_snapshot = None
    assert casework.policy_gate(row,category)["identity_hiding"] is None


def test_receipt_lifecycle(eligible):
    s = eligible
    assert s.c.post(s.url, headers=s.other).status_code == 404
    d, t = prepared(s)
    assert prepared(s)[0]["id"] == d["id"]
    r = confirm(s.c, s.owner, d, t)
    assert r.status_code == 200, r.text
    child = r.json()
    assert child["status"] == "resolved" and child["id"] != s.gid
    assert confirm(s.c, s.owner, d, t).json()["id"] == child["id"]
    path = "/api/v1/casework/mine/" + child["id"]
    assert s.c.get(path + "/resolutions", headers=s.other).status_code == 404
    hist = s.c.get(path + "/resolutions", headers=s.owner).json()
    (decision,) = hist["history"]
    assert decision["actor_type"] == "SYSTEM"
    with Session(s.db) as db:
        parent = db.get(Grievance, s.gid)
        assert parent.status == "routed" and parent.reference in decision["note"]
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.action == "receipt.issue")
            )
            == 1
        )
    assert (
        s.c.post(
            path + "/decisions",
            headers=s.owner,
            json=dict(
                action="dispute",
                confirmed=True,
                version=hist["version"],
                resolution=decision["id"],
                note="Check receipt",
            ),
        ).json()["status"]
        == "reopened"
    )
    second, token = prepared(s)
    assert confirm(s.c, s.owner, second, token).json()["status"] == "awaiting_human_review"


@pytest.mark.parametrize("change", ["sensitive", "hidden", "uncertain", "revoked", "policy"])
def test_policy_rechecked_at_confirmation(eligible, change):
    s = eligible
    d, t = prepared(s)
    with Session(s.db) as db, db.begin():
        cat = db.get(Category, s.cat)
        if change == "sensitive":
            cat.is_sensitive = True
        elif change == "hidden":
            cat.is_identity_hiding = True
        elif change == "uncertain":
            db.get(Grievance, s.gid).human_review_required = True
        elif change == "policy":
            db.scalar(
                select(Category).where(Category.external_id == routine_receipt.SERVICE)
            ).source_payload = {}
        else:
            db.get(Grievance, s.gid).department_id = s.other_dep
    assert confirm(s.c, s.owner, d, t).json()["status"] == "awaiting_human_review"
    assert s.c.post(s.url, headers=s.owner).status_code == 404


def test_failure_is_atomic(eligible, monkeypatch):
    s = eligible
    d, t = prepared(s)

    def fail(*args):
        raise RuntimeError("fixture persistence failure")

    monkeypatch.setattr(routine_receipt, "append_audit", fail)
    response = confirm(s.c, s.owner, d, t)
    assert response.status_code == 500
    assert "fixture persistence failure" not in response.text
    with Session(s.db) as db:
        assert db.get(GrievanceDraft, d["id"]).state == "awaiting_citizen_confirmation"
        assert db.scalar(select(Grievance.id).where(Grievance.source_draft_id == d["id"])) is None


def test_advisory_boundaries(eligible, monkeypatch):
    s = eligible

    def detail():
        return s.c.get(s.case, headers=s.staff).json()["advisory"]

    actual = detail()
    with Session(s.db) as db:
        event = db.scalars(select(AuditEvent).where(AuditEvent.action == "advisory.infer")).one()
        assert event.model_id == actual["model"] and event.confidence == actual["confidence"]
    assert (
        actual["sentiment"] == "negative" and 0.7 <= actual["confidence"] <= 1 and actual["summary"]
    )
    assert s.c.get(s.case, headers=s.other).status_code != 200
    assert officer_advisory.infer("I am delighted and grateful.", "en")["sentiment"] == "positive"
    assert officer_advisory.infer("Not happy about this.", "en")["confidence"] is None
    assert officer_advisory.infer("The pipe is blue.", "en")["confidence"] is None
    assert officer_advisory.infer("test", "mr") == {"state": "unsupported"}

    def fail(*args):
        raise RuntimeError("private failure detail")

    monkeypatch.setattr(officer_advisory, "infer", fail)
    assert detail() == {"state": "unavailable"}
    with Session(s.db) as db, db.begin():
        db.get(Grievance, s.gid).human_review_required = True
    assert detail() == {"state": "policy_withheld"}


def test_duplicate_parent_blocks_eligibility(eligible):
    from test_registration import make_preview

    from app.models.duplicates import DuplicatePair

    s = eligible
    d, token = prepared(s)
    other, t = make_preview(s.c, s.owner, "Another fictional request")
    other_id = confirm(s.c, s.owner, other, t).json()["id"]
    with Session(s.db) as db, db.begin():
        first, second = sorted((s.gid, other_id))
        db.add(
            DuplicatePair(
                first_id=first,
                second_id=second,
                first_version=1,
                second_version=1,
                department_id=s.dep,
                state="pending",
                assessment={},
            )
        )
    assert confirm(s.c, s.owner, d, token).json()["status"] == "awaiting_human_review"
    assert s.c.post(s.url, headers=s.owner).status_code == 404


def test_free_text_cannot_select_service(eligible):
    from test_registration import make_preview

    s = eligible
    parent = s.c.get(s.case, headers=s.staff).json()
    d, token = make_preview(s.c, s.owner, routine_receipt.REQUEST + parent["reference"])
    assert confirm(s.c, s.owner, d, token).json()["status"] == "awaiting_human_review"


def test_ordinary_app_cannot_fulfill_and_edit_invalidates_binding(eligible):
    s = eligible
    draft, token = prepared(s)
    s.c.app.state.receipt_service = False
    assert s.c.post(s.url, headers=s.owner).status_code == 404
    assert confirm(s.c, s.owner, draft, token).json()["status"] == "awaiting_human_review"
    s.c.app.state.receipt_service = True
    fresh, _ = prepared(s)
    response = s.c.patch(
        f"{BASE}/{fresh['id']}",
        headers=s.owner,
        json={"expected_version": fresh["version"], "complaint_text": "Please repair the lamp."},
    )
    assert response.status_code == 200, response.text
    edited = response.json()
    preview = s.c.get(f"{BASE}/{edited['id']}/preview", headers=s.owner).json()
    assert confirm(s.c, s.owner, edited, preview["preview_token"]).json()["human_review_required"]

@pytest.mark.parametrize("statement", [
    "I am neither happy nor pleased.",
    "We are not satisfied or delighted.",
    "We aren't pleased with the response.",
    "Grateful for assistance. Frustrated by repeated delays.",
    "Perhaps the staff are helpful.",
    "Are residents happy and satisfied?",
    "A lamp is blue.",
])
def test_uncertain_tone_abstains(statement):
    result = officer_advisory.infer(statement, "en")
    assert result["summary"] == statement or result["summary"] in statement
    assert result["sentiment"] is None and result["confidence"] is None


@pytest.mark.parametrize("restrict", [False, True])
def test_graph_receipt_confirmation(eligible, restrict):
    from uuid import uuid4

    from sqlalchemy.orm import sessionmaker
    from test_workflow import reply

    from app.api.v1.auth import auth_settings
    from app.core.errors import DomainError
    from app.workflow.contracts import Start
    from app.workflow.runtime import WorkflowRuntime
    from app.workflow.tools import Tools

    s = eligible
    d, token = prepared(s)
    actor = s.c.get("/api/v1/auth/me", headers=s.owner).json()["id"]
    tools = Tools(sessionmaker(s.db), s.c.app.dependency_overrides[auth_settings](),
                  receipt_service=True)
    runtime = WorkflowRuntime(tools)
    status = runtime.start(actor, Start(kind="draft", resource=d["id"]), uuid4())
    assert status.gate == "confirmation"
    if restrict:
        with Session(s.db) as db, db.begin():
            db.get(Category, s.cat).is_sensitive = True
    answer = reply(status, "confirm", confirmation={
        "expected_version": status.resource_version, "confirmed": True, "preview_token": token,
    })
    with pytest.raises(DomainError):
        runtime.resume(str(uuid4()), status.run, answer)
    result = runtime.resume(actor, status.run, answer)
    assert result.outcome == "registered"
    with pytest.raises(DomainError):
        runtime.resume(actor, status.run, answer)
    path = "/api/v1/casework/mine/" + str(result.registered_grievance) + "/resolutions"
    history = s.c.get(path, headers=s.owner).json()
    assert history["receipt_available"] is False
    assert history["status"] == ("awaiting_human_review" if restrict else "resolved")
    if not restrict:
        assert [entry["actor_type"] for entry in history["history"]] == ["SYSTEM"]
    assert s.c.get(s.mine + "/resolutions", headers=s.owner).json()["receipt_available"] is (not restrict)
