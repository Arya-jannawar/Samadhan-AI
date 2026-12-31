"""Fictional Phase 7 integration using real LangGraph interrupts and disposable migrated SQL."""

from uuid import uuid4

import pytest
from sqlalchemy import func, select
from test_authenticated_history import prepare_release
from test_authenticated_history import reviewed_case as reviewed_case
from test_duplicates import case as duplicate_case  # noqa: F401
from test_duplicates import grant
from test_sla import DAY, START
from test_sla import sample as sample

from app.api.v1 import workflows
from app.api.v1.auth import auth_settings
from app.core.errors import DomainError
from app.models import ActorAuthorizationVersion, Category, Grievance, GrievanceDraft, User
from app.models.sla import SlaMandate
from app.services.grievance_registration import preview
from app.workflow.contracts import FictionalProvider, Resume, Start
from app.workflow.tools import Tools

pytest.importorskip(
    "langgraph.graph", reason="Install the approved workflow extra to run LangGraph integration"
)
from app.workflow.runtime import WorkflowRuntime


@pytest.fixture
def setup(request):
    c = request.getfixturevalue("duplicate_case")
    config = c.client.app.dependency_overrides[auth_settings]()
    tools = Tools(c.sessions, config, duplicates=c.service)
    runtime = WorkflowRuntime(tools)
    with c.sessions.begin() as db:
        db.add(ActorAuthorizationVersion(actor_id=c.owner.id, version=1))
        d = GrievanceDraft(
            owner_id=c.owner.id,
            complaint_text="Private fictional account of an incident",
            language="en",
            proposed_category_id=c.cat.id,
            classification_state="classified",
            human_review_required=False,
            state="awaiting_citizen_confirmation",
        )
        db.add(d)
        db.flush()
        key = d.id
    return c, tools, runtime, Start(kind="draft", resource=key)


def reply(status, decision, **fields):
    return Resume(
        revision=status.revision, interrupt_id=status.interrupt_id, decision=decision, **fields
    )


def test_owner_confirmation_replay_and_private_checkpoints(setup):
    c, t, r, req = setup
    s = r.start(c.owner.id, req, uuid4())
    for _ in range(3):
        assert s.gate == "clarification" and s.target
        answer = reply(
            s, "clarify", clarification={"expected_version": s.resource_version, "unknown": True}
        )
        s = r.resume(c.owner.id, s.run, answer)
        with pytest.raises(DomainError):
            r.resume(c.owner.id, s.run, answer)
    assert s.gate == "confirmation"
    with c.sessions() as db:
        p = preview(db, c.owner.id, str(req.resource), t.settings)
    verdict = reply(
        s,
        "confirm",
        confirmation={
            "expected_version": s.resource_version,
            "confirmed": True,
            "preview_token": p.preview_token,
        },
    )
    result = r.resume(c.owner.id, s.run, verdict)
    assert result.outcome == "registered" and result.result == "registered"
    with pytest.raises(DomainError):
        r.resume(c.owner.id, s.run, verdict)
    with c.sessions() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Grievance)
                .where(Grievance.source_draft_id == str(req.resource))
            )
            == 1
        )
    for checkpoint in r.saver.list({"configurable": {"thread_id": str(s.run)}}):
        assert "Private fictional" not in repr(checkpoint) and p.preview_token not in repr(
            checkpoint
        )
    assert r.events(c.owner.id, s.run)


@pytest.mark.parametrize("reason", ["restricted", "review", "unclassified", "unknown"])
def test_privacy_precedes_provider_and_authority_is_current(setup, reason):
    c, t, r, req = setup

    class Never:
        def extract(self, *a):
            pytest.fail("Restricted input reached provider")

    t.provider = Never()
    with c.sessions.begin() as db:
        d = db.get(GrievanceDraft, str(req.resource))
        if reason == "restricted":
            db.get(Category, c.cat.id).is_identity_hiding = True
        elif reason == "unknown":
            db.get(Category, c.cat.id).is_sensitive = None
        elif reason == "review":
            d.human_review_required = True
        else:
            d.classification_state = "proposed"
            d.human_review_required = True
    s = r.start(c.owner.id, req, uuid4())
    assert s.gate in ("sensitive_review", "classification_review")
    with pytest.raises(DomainError):
        r.resume(c.outsider.id, s.run, reply(s, "recheck"))
    with c.sessions.begin() as db:
        db.get(User, c.owner.id).is_active = False
    with pytest.raises(DomainError):
        r.resume(c.owner.id, s.run, reply(s, "recheck"))


@pytest.mark.parametrize("failure", ["timeout", "malformed", "unavailable"])
def test_provider_failures_are_bounded_and_safe(setup, failure):
    c, t, r, req = setup
    calls = []

    class Failed(FictionalProvider):
        def extract(self, *args):
            calls.append(1)
            if failure == "timeout":
                raise TimeoutError("private provider details")
            if failure == "unavailable":
                raise ConnectionError("private provider details")
            return {"free_text": "private provider details"}

    t.provider = Failed()
    s = r.start(c.owner.id, req, uuid4())
    assert s.outcome == "unavailable" and len(calls) == (2 if failure == "timeout" else 1)
    assert "private provider details" not in repr(r.events(c.owner.id, s.run))


def test_replayed_interruption_and_budget_bound(setup):
    c, t, r, req = setup
    with c.sessions.begin() as db:
        db.get(GrievanceDraft, str(req.resource)).human_review_required = True
    s = r.start(c.owner.id, req, uuid4())
    old = reply(s, "recheck")
    s = r.resume(c.owner.id, s.run, old)
    with pytest.raises(DomainError):
        r.resume(c.owner.id, s.run, old)
    for _ in range(7):
        s = r.resume(c.owner.id, s.run, reply(s, "recheck"))
    assert s.outcome == "budget_exhausted" and not s.interrupt_id


def test_uncertain_provider_cannot_supply_authority(setup):
    c, t, r, req = setup

    class Uncertain(FictionalProvider):
        def classify(self, language, category, department):
            return {"category": category, "department": department, "confidence": None}

    t.provider = Uncertain()
    s = r.start(c.owner.id, req, uuid4())
    for _ in range(3):
        s = r.resume(
            c.owner.id,
            s.run,
            reply(
                s,
                "clarify",
                clarification={"expected_version": s.resource_version, "unknown": True},
            ),
        )
    assert s.gate == "classification_review"
    with pytest.raises(DomainError):
        r.resume(
            c.owner.id,
            s.run,
            reply(
                s,
                "confirm",
                confirmation={
                    "expected_version": s.resource_version,
                    "confirmed": True,
                    "preview_token": "fictional",
                },
            ),
        )


def test_audit_failure_rolls_back_clarification(setup, monkeypatch):
    c, t, r, req = setup
    s = r.start(c.owner.id, req, uuid4())

    def fail(*args):
        raise RuntimeError("fictional audit failure")

    monkeypatch.setattr("app.services.protected_mutation.append_audit", fail)
    v = reply(s, "clarify", clarification={"expected_version": s.resource_version, "unknown": True})
    assert r.resume(c.owner.id, s.run, v).error == "transaction_uncertain"
    with c.sessions() as db:
        assert db.get(GrievanceDraft, str(req.resource)).version == s.resource_version
    with pytest.raises(DomainError):
        r.resume(c.owner.id, s.run, v)


def test_fictional_rag_handoff_uses_existing_release_receipt(reviewed_case):
    from app.models import ReleaseReceipt

    c = reviewed_case
    backend, req, _, _ = prepare_release(c)
    r = WorkflowRuntime(Tools(c.sessions, c.config, rag=backend))
    status = r.start(req.actor, Start(kind="grievance", resource=req.grievance), req.correlation)
    assert status.historical_outcome == "advisory"
    events = r.case_events(req.grievance, r.entries[status.run].source_department, req.correlation)
    assert events and events[0].node == "privacy"
    assert all(event.run == status.run and event.finished >= event.started for event in events)
    with c.sessions() as db:
        receipt = db.get(ReleaseReceipt, r.entries[status.run].state["receipt"])
        assert receipt.audit_event_id
    assert "supporting_ids" not in status.model_dump()


def test_conditional_staff_handoffs_and_mandates(sample):
    c = sample.c
    sample.clock[0] = START + 3 * DAY
    t = Tools(c.sessions, None, duplicates=c.service, sla=sample.service)
    r = WorkflowRuntime(t)
    s = r.start(c.staff.id, Start(kind="grievance", resource=sample.gid), uuid4())
    assert s.gate == "duplicate_review" and s.target
    decision = reply(
        s,
        "review_duplicate",
        duplicate={"version": s.target_version, "decision": "accept", "reason": "same_incident"},
    )
    with pytest.raises(DomainError) as denied:
        r.resume(c.staff.id, s.run, decision)
    assert denied.value.status_code == 403
    grant(c)
    s = r.resume(c.staff.id, s.run, decision)
    assert s.gate == "escalation_review"
    with c.sessions.begin() as db:
        db.add(SlaMandate(actor_id=c.staff.id, department_id=c.dep.id, operation="review"))
    verdict = reply(
        s,
        "review_escalation",
        escalation={
            "version": s.target_version,
            "decision": "accept",
            "reason": "supervisor_review_needed",
        },
    )
    assert r.resume(c.staff.id, s.run, verdict).result == "escalation_reviewed"
    with pytest.raises(DomainError):
        r.resume(c.staff.id, s.run, verdict)
    with c.sessions() as db:
        assert db.get(Grievance, sample.gid).status == "routed"


def test_concurrent_resume_consumes_one_ticket(setup):
    from concurrent.futures import ThreadPoolExecutor

    c, t, r, req = setup
    s = r.start(c.owner.id, req, uuid4())
    question = reply(
        s, "clarify", clarification={"expected_version": s.resource_version, "unknown": True}
    )

    def decide():
        try:
            return r.resume(c.owner.id, s.run, question).result
        except DomainError as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: decide(), range(2)))
    assert set(results) == {409, "clarified"}


def test_unknown_action_acknowledgement_never_retries(setup, monkeypatch):
    c, t, r, req = setup
    s = r.start(c.owner.id, req, uuid4())
    calls = []

    def unknown(*args):
        calls.append(1)
        raise RuntimeError("unknown commitment")

    monkeypatch.setattr(t, "apply", unknown)
    v = reply(s, "clarify", clarification={"expected_version": 1, "unknown": True})
    assert r.resume(c.owner.id, s.run, v).outcome == "reconcile"
    with pytest.raises(DomainError):
        r.resume(c.owner.id, s.run, v)
    assert len(calls) == 1


def test_isolated_api_and_expiry(setup):
    c, t, r, req = setup
    client = c.client
    if "/api/v1/workflows" not in client.app.openapi()["paths"]:
        client.app.include_router(workflows.router, prefix="/api/v1")
    client.app.dependency_overrides[workflows.runtime] = lambda: r
    path = "/api/v1/workflows"
    data = Start(kind="grievance", resource=c.rows[0].id).model_dump(mode="json")
    assert client.post(path, json=data).status_code == 401
    assert client.post(path, json=data, headers=c.outsider_headers).status_code == 404
    res = client.post(path, json=data, headers=c.headers)
    assert res.status_code == 201 and res.headers["cache-control"] == "no-store"
    run = res.json()["run"]
    assert client.get(path + "/" + run + "/events", headers=c.outsider_headers).status_code == 404
    response = client.post(
        path + "/" + run + "/resume",
        headers=c.headers,
        json={"decision": "cancel", "revision": 1, "interrupt_id": res.json()["interrupt_id"]},
    )
    assert response.json()["outcome"] == "cancelled"
    r.clock = lambda: float("inf")
    assert client.get(path + "/" + run, headers=c.headers).status_code == 404


def test_case_timeline_is_bounded_ordered_filtered_and_expires(setup):
    from datetime import UTC, datetime, timedelta

    from app.workflow.contracts import Event
    from app.workflow.runtime import Entry

    _, _, runtime, request = setup
    now = datetime.now(UTC)
    correlation = uuid4()
    run = uuid4()
    state = dict(kind="grievance", resource=str(request.resource))
    dep = uuid4()
    row = Entry(state, runtime.clock() + 900, source_department=str(dep))
    runtime.entries[run] = row
    for second in reversed(range(105)):
        stamp = now + timedelta(seconds=second)
        runtime._event(
            Event(
                run=run,
                correlation=correlation,
                node="privacy",
                started=stamp,
                finished=stamp,
                handoff="human",
                outcome="waiting",
                retry=0,
            )
        )
    for kind, key in [("draft", request.resource), ("grievance", uuid4())]:
        runtime.entries[uuid4()] = Entry(
            dict(kind=kind, resource=str(key)),
            row.expires,
            source_department=str(dep),
            events=[row.events[0]],
        )
    results = runtime.case_events(request.resource, dep, correlation)
    assert [e.started for e in results] == [now + timedelta(seconds=i) for i in range(5, 105)]
    assert set(results[0].model_dump()) == {
        "run",
        "correlation",
        "node",
        "started",
        "finished",
        "handoff",
        "outcome",
        "retry",
        "tool",
        "reason",
        "execution",
        "error",
    }
    assert runtime.case_events(request.resource, dep, uuid4()) == []
    assert runtime.case_events(request.resource, uuid4(), correlation) == []
    row.expires = runtime.clock()
    assert runtime.case_events(request.resource, dep, None) == []
    runtime._event(results[0])
    assert runtime.telemetry() == {
        "dropped_events": 1,
        "counts": [{"node": "privacy", "outcome": "waiting", "count": 105}],
    }


def test_diagnostic_storage_failure_preserves_graph_decision(setup):
    c, _, runtime, request = setup
    status = runtime.start(c.owner.id, request, uuid4())

    class Unavailable:
        def append(self, _event):
            raise OSError("fictional diagnostic outage")

    runtime.entries[status.run].events = Unavailable()
    result = runtime.resume(c.owner.id, status.run, reply(status, "cancel"))
    assert result.outcome == "cancelled" and not result.interrupt_id
    assert runtime.telemetry()["dropped_events"] == 1
    assert "outage" not in repr(runtime.telemetry())
