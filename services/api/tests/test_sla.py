"""Fictional SLA fixtures only. Clocks are injected; no notifications or historical import."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from test_duplicates import case as duplicate_case  # noqa: F401 (pytest fixture)
from test_duplicates import grant

from alembic import command
from app.api.v1 import sla as api
from app.core.errors import DomainError
from app.models import AuditEvent, Category, Grievance, GrievanceDraft, GrievanceStatusEvent
from app.models.sla import SlaMandate, SlaProposal
from app.schemas.duplicates import Detection
from app.schemas.sla import Adjustment, Policy, Signals, Verdict
from app.services.sla import SlaService
from app.services.sla_analysis import Baseline, Observation, RiskPolicy, deadline, summarize

START = datetime(2026, 1, 5, 12, tzinfo=UTC)
DAY = timedelta(days=1)


def transition(db, row, when, old, new, reason, actor):
    db.add(
        GrievanceStatusEvent(
            grievance_id=row.id,
            previous_status=old,
            new_status=new,
            reason_code=reason,
            created_at=when,
            actor_type="HUMAN",
            actor_id=actor,
            correlation_id=str(uuid4()),
        )
    )
    row.status = new


@pytest.fixture
def sample(request):
    c = request.getfixturevalue("duplicate_case")
    clock = [START + DAY]
    policy = Policy(
        category_id=c.cat.id,
        department_id=c.dep.id,
        version="fixture-1",
        days=2,
        priority="HIGH",
        effective_from=START - 10 * DAY,
        provenance="fictional_fixture",
    )
    with c.sessions.begin() as db:
        db.get(Category, c.cat.id).source_payload = {
            "category_id": c.cat.external_id,
            "responsible_department_id": c.dep.external_id,
            "sla_days": "2",
            "default_priority": "HIGH",
        }
        for i, original in enumerate(c.rows):
            row = db.get(Grievance, original.id)
            start = START + timedelta(hours=i)
            draft = db.get(GrievanceDraft, row.source_draft_id)
            draft.confirmed_at = start - timedelta(seconds=1)
            draft.proposed_category_id = c.cat.id
            transition(db, row, start, None, "registered", "registered", c.owner.id)
            transition(
                db, row, start + timedelta(seconds=1), "registered", "routed", "routed", c.staff.id
            )
    service = SlaService(c.sessions, policies=(policy,), clock=lambda: clock[0])
    gid = c.rows[0].id
    actor = c.staff.id
    path = f"/api/v1/grievances/{gid}/sla"
    assert c.client.get(path, headers=c.headers).status_code in (200, 404, 503)
    if not any(getattr(r, "path", "").endswith("/sla") for r in c.client.app.routes):
        c.client.app.include_router(api.router, prefix="/api/v1")
    c.client.app.dependency_overrides[api.sla_service] = lambda: service
    return SimpleNamespace(**locals())


@pytest.mark.parametrize(
    ("elapsed", "resolved", "state"),
    [
        (1, None, "on_track"),
        (1.7, None, "approaching_deadline"),
        (2, None, "approaching_deadline"),
        (2.001, None, "breached"),
        (3, 1, "resolved_within_sla"),
        (3, 2, "resolved_within_sla"),
        (3, 2.2, "resolved_after_sla"),
    ],
)
def test_clock_boundaries(elapsed, resolved, state):
    d = deadline(
        START,
        START + 2 * DAY,
        START + 2 * DAY,
        (START + elapsed * DAY).astimezone(timezone(timedelta(hours=5, minutes=30))),
        START + resolved * DAY if resolved else None,
    )
    assert d.state == state
    assert d.elapsed_seconds == pytest.approx((resolved or elapsed) * 86400)
    assert d.overdue_seconds == pytest.approx(max(0, (resolved or elapsed) - 2) * 86400)
    assert not (d.overdue_seconds and d.remaining_seconds)


def test_invalid_clock_policy():
    with pytest.raises(ValueError):
        deadline(START.replace(tzinfo=None), START + DAY, START + DAY, START)
    assert deadline(START, START + DAY, START, START).state == "insufficient_information"
    assert (
        deadline(START, START + DAY, START + DAY, START - DAY).state == "insufficient_information"
    )
    with pytest.raises(ValidationError):
        RiskPolicy(high=0.2, moderate=0.4)
    with pytest.raises(ValidationError):
        Policy(
            category_id=uuid4(),
            department_id=uuid4(),
            version="p",
            days=0,
            priority="HIGH",
            effective_from=START,
            provenance="fictional_fixture",
        )


def test_approved_history_and_censoring():
    dep, cat, approver, attester = uuid4(), uuid4(), uuid4(), uuid4()

    def row(n, **extra):
        values = dict(
            source="fictional_fixture",
            record_id=uuid4(),
            category_id=cat,
            department_id=dep,
            submitted=START,
            observed_at=START + 8 * DAY,
            deadline=START + 2 * DAY,
            resolved=START + n * DAY,
            resolution_actor="HUMAN_OFFICER",
            approved_by=approver,
            attested_by=attester,
            restricted=False,
            requires_review=False,
        )
        return Observation(**(values | extra))

    rows = [row(n) for n in range(1, 6)] + [
        row(1, resolved=None),
        row(1, resolution_actor="AI_SYSTEM_DEMO"),
        row(1, attested_by=approver),
        row(1, department_id=uuid4()),
        row(1, restricted=None),
        row(1, requires_review=True),
    ]

    def stats(data, category=cat):
        return summarize(
            data, department=dep, category=category, at=START + 9 * DAY, provenance="fixture-v1"
        )

    result = stats(rows)
    assert (
        result.completed,
        result.censored,
        result.median_seconds,
        result.p90_seconds,
        result.breach_rate_completed,
    ) == (5, 1, 3 * 86400, 5 * 86400, 0.6)
    assert result.duration_buckets == (1, 2, 2, 0)
    assert result.latest_observation == START + 8 * DAY and stats(rows, None).scope == "department"
    assert stats(rows[:2]).median_seconds is None and stats([]).breach_rate_completed is None
    with pytest.raises(ValueError):
        stats([rows[0], rows[0]])


def test_tracking_priority_and_adjustments(sample):
    s = sample
    c = s.c
    assert s.service.view(s.actor, s.gid).observed.state == "insufficient_information"
    first = s.service.refresh(s.actor, s.gid, uuid4())
    assert (
        first.observed.registration == START and first.observed.original_deadline == START + 2 * DAY
    )
    assert first.risk.band in {"moderate", "low"} and "workload_pressure" in first.risk.missing
    assert (
        Baseline()
        .assess(first.observed, s.policy, "routed", Signals(safety=1.0), None)
        .priority_score
        > first.risk.priority_score
    )
    replacement = s.policy.model_copy(
        update=dict(version="fixture-2", days=4, effective_from=START + DAY)
    )
    s.service.policies = (replacement,)
    with c.sessions.begin() as db:
        db.get(Category, c.cat.id).source_payload = {}
    assert s.service.refresh(s.actor, s.gid, uuid4()).policy == s.policy
    change = Adjustment(policy_basis="fixture-2", reason="authorized_extension")
    with pytest.raises(DomainError) as denied:
        s.service.adjust(s.actor, s.gid, 0, change, uuid4())
    assert denied.value.status_code == 403
    with c.sessions.begin() as db:
        db.add(SlaMandate(actor_id=s.actor, department_id=c.dep.id, operation="adjust"))
    adjusted = s.service.adjust(s.actor, s.gid, 0, change, uuid4())
    assert (
        adjusted.observed.original_deadline == START + 2 * DAY
        and adjusted.observed.deadline == START + 4 * DAY
    )
    assert adjusted.policy.version == "fixture-1" and adjusted.adjustment_version == 1
    with pytest.raises(DomainError):
        s.service.adjust(s.actor, s.gid, 0, change, uuid4())
    with c.sessions.begin() as db:
        db.get(Grievance, s.gid).department_id = c.other.id
    with pytest.raises(DomainError):
        s.service.view(s.actor, s.gid)
    assert s.service.view(c.outsider.id, s.gid).observed.deadline == START + 4 * DAY


def test_elevated_risk_before_breach(sample):
    s = sample
    s.clock[0] = START + 1.9 * DAY
    view = s.service.refresh(s.actor, s.gid, uuid4())
    assert view.risk.band == "high" and view.observed.overdue_seconds == 0
    assert not view.risk.priority_signals and "population" in view.risk.missing
    assert {a.kind for a in s.service.alerts(s.actor, s.gid, 20, 0)} == {
        "elevated_risk",
        "approaching_deadline",
        "escalation_review",
    }
    s.clock[0] = START + 3 * DAY
    assert not s.service.alerts(s.actor, s.gid, 20, 0)


def test_monitor_refreshes_scoped_cases_without_duplicate_alerts(sample):
    s = sample
    s.clock[0] = START + 1.9 * DAY
    with pytest.raises(DomainError) as denied:
        s.service.monitor_page(s.c.outsider.id, s.c.dep.id, uuid4())
    assert denied.value.status_code == 404

    report, cursor = s.service.monitor_page(s.actor, s.c.dep.id, uuid4())
    assert cursor is None
    assert any(str(item.grievance_id) == s.gid for item in report.items)
    initial = s.service.alerts(s.actor, s.gid, 20, 0)
    assert {alert.kind for alert in initial} == {
        "elevated_risk", "approaching_deadline", "escalation_review"
    }
    s.service.monitor_page(s.actor, s.c.dep.id, uuid4())
    retried = s.service.alerts(s.actor, s.gid, 20, 0)
    assert retried == initial


def test_missing_policy_and_unknown_chronology(sample):
    s = sample
    c = s.c
    s.service.policies = ()
    for _ in range(2):
        assert (
            s.service.refresh(s.actor, s.gid, uuid4()).observed.state == "insufficient_information"
        )
    alerts = s.service.alerts(s.actor, s.gid, 20, 0)
    assert [a.kind for a in alerts] == ["policy_unavailable"]
    s.service.policies = (s.policy, s.policy)
    assert s.service.refresh(s.actor, s.gid, uuid4()).policy is None
    s.service.policies = (s.policy,)
    with c.sessions.begin() as db:
        db.get(Category, c.cat.id).source_payload = {"sla_days": "bad"}
    assert s.service.refresh(s.actor, s.gid, uuid4()).policy is None
    with c.sessions.begin() as db:
        db.get(Category, c.cat.id).source_payload = {
            "category_id": c.cat.external_id,
            "responsible_department_id": c.dep.external_id,
            "sla_days": "2",
            "default_priority": "HIGH",
        }
        db.get(Grievance, s.gid).status = "closed"
    assert s.service.refresh(s.actor, s.gid, uuid4()).observed.state == "insufficient_information"


def test_http_alerts_authorization_and_resolution(sample):
    s = sample
    c = s.c
    assert c.client.get(s.path).status_code == 401
    assert c.client.get(s.path, headers=c.outsider_headers).status_code == 404
    s.clock[0] = START + 3 * DAY
    for _ in range(2):
        assert (
            c.client.post(s.path + "/assessments", headers=c.headers).json()["observed"]["state"]
            == "breached"
        )
    alerts = c.client.get(s.path + "/alerts", headers=c.headers)
    assert alerts.status_code == 200 and {a["kind"] for a in alerts.json()} == {
        "actual_breach",
        "escalation_review",
    }
    assert (
        "Fictional private body" not in alerts.text
        and alerts.headers["cache-control"] == "no-store"
    )
    proposal = c.client.post(s.path + "/escalations", headers=c.headers).json()
    review = "/api/v1/sla/escalations/" + proposal["id"] + "/review"
    body = {"version": 1, "decision": "accept", "reason": "supervisor_review_needed"}
    assert c.client.post(review, json=body, headers=c.headers).status_code == 403
    assert c.client.get(review[:-7], headers=c.outsider_headers).status_code == 404
    with c.sessions.begin() as db:
        db.add(SlaMandate(actor_id=s.actor, department_id=c.dep.id, operation="review"))
        transition(
            db,
            db.get(Grievance, s.gid),
            START + 2.5 * DAY,
            "routed",
            "resolved",
            "resolved",
            s.actor,
        )
    result = s.service.refresh(s.actor, s.gid, uuid4())
    assert result.observed.state == "resolved_after_sla" and result.risk.band == "unavailable"
    assert c.client.get(s.path + "/alerts", headers=c.headers).json() == []
    assert c.client.post(review, json=body, headers=c.headers).status_code == 409
    with c.sessions.begin() as db:
        transition(
            db,
            db.get(Grievance, s.gid),
            START + 2.9 * DAY,
            "resolved",
            "reopened",
            "reopened",
            s.actor,
        )
    result = s.service.refresh(s.actor, s.gid, uuid4())
    assert result.observed.state == "breached" and result.observed.deadline == START + 2 * DAY
    assert result.risk.band == "unavailable" and result.risk.score is None
    assert c.client.post(review, json=body, headers=c.headers).status_code == 409
    with c.sessions.begin() as db:
        db.get(Category, c.cat.id).is_sensitive = None
    assert c.client.get(s.path, headers=c.headers).status_code == 404
    with c.sessions.begin() as db:
        db.get(Category, c.cat.id).is_sensitive = True
    assert c.client.get(s.path + "/alerts", headers=c.headers).status_code == 404


@pytest.mark.parametrize("op", ["accept", "reject"])
def test_atomic_review_and_repeated_evaluation(sample, monkeypatch, op):
    s = sample
    c = s.c
    s.clock[0] = START + 3 * DAY
    p = s.service.propose(s.actor, s.gid, uuid4())
    assert s.service.propose(s.actor, s.gid, uuid4()).id == p.id
    verdict = Verdict(
        version=1,
        decision=op,
        reason="supervisor_review_needed" if op == "accept" else "not_warranted",
    )
    with c.sessions.begin() as db:
        db.add(SlaMandate(actor_id=s.actor, department_id=c.dep.id, operation="review"))

    def decide():
        try:
            return s.service.review(s.actor, str(p.id), verdict, uuid4()).action
        except DomainError as exc:
            return exc.status_code

    with monkeypatch.context() as m:

        def fail(*args):
            raise RuntimeError("private audit failure")

        m.setattr("app.services.sla.append_audit", fail)
        assert decide() == 503
    assert s.service.inspect(s.actor, str(p.id)).state == "pending"
    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = list(workers.map(lambda _: decide(), range(2)))
    assert (
        409 in outcomes
        and ("mock_supervisor_review" if op == "accept" else "no_action") in outcomes
    )
    s.service.refresh(s.actor, s.gid, uuid4())
    with c.sessions() as db:
        item = db.get(SlaProposal, str(p.id))
        assert db.get(AuditEvent, item.decision_audit_id).actor_id == s.actor
        assert db.scalar(select(func.count()).select_from(SlaProposal)) == 1
        assert db.get(Grievance, s.gid).status == "routed"
    for statement in (
        "UPDATE sla_proposals SET basis='changed' WHERE id=:id",
        "DELETE FROM sla_proposals WHERE id=:id",
    ):
        with pytest.raises(IntegrityError, match="Retained SLA proposal"), c.engine.begin() as conn:
            conn.execute(text(statement), {"id": str(p.id)})
    with c.engine.connect() as conn:
        cfg = Config("alembic.ini")
        cfg.attributes["connection"] = conn
        with pytest.raises(RuntimeError, match="Retained SLA"):
            command.downgrade(cfg, "174bb971a05d")
        assert conn.scalar(text("select version_num from alembic_version")) == "24c6a19be803"


def test_group_deadlines_and_scoped_queue(sample):
    s = sample
    c = s.c
    grant(c)
    all_views = s.service.department(s.actor, c.dep.id, 5, 0, refresh=True, correlation=uuid4())
    assert len(all_views.items) == 3
    assert [v.risk.priority_score for v in all_views.items] == sorted(
        [v.risk.priority_score for v in all_views.items], reverse=True
    )
    candidate = c.service.detect(s.actor, s.gid, Detection(), uuid4()).candidates[0]
    pid = str(candidate.pair_id)
    c.service.decide(s.actor, pid, 1, "accept", "same_incident", uuid4())
    group = s.service.group(s.actor, pid)
    assert len({v.observed.deadline for v in group.items}) == 2 and group.scope == "reviewed_roster"
    with pytest.raises(DomainError):
        s.service.group(c.outsider.id, pid)
    c.service.decide(s.actor, pid, 2, "withdraw", "incorrect_link", uuid4())
    with pytest.raises(DomainError):
        s.service.group(s.actor, pid)
    assert s.service.view(s.actor, s.gid).observed.deadline == START + 2 * DAY
