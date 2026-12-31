"""Isolated staff SLA service. No caller-supplied registration, workload, deadline or risk inputs."""

from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select, text, update
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import DomainError
from app.models import Category, Department, Grievance, GrievanceDraft, GrievanceStatusEvent
from app.models.sla import SlaAdjustment, SlaAlert, SlaAssessment, SlaClock, SlaMandate, SlaProposal
from app.rag.safety import staff_scope
from app.schemas.duplicates import ReviewedGroup
from app.schemas.sla import Alert, Deadline, MockAction, Policy, Proposal, Signals, Summary, View
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.duplicates import DuplicateService
from app.services.mock_delivery import enqueue
from app.services.release_locks import lock_domains
from app.services.sla_analysis import Baseline, History, RiskEngine, deadline, summarize, utc


def hidden():
    return DomainError("resource_unavailable", "Resource unavailable", 404)


def stale():
    return DomainError("sla_conflict", "SLA context changed; refresh before review", 409)


@contextmanager
def transaction(sessions):
    try:
        with sessions.begin() as db:
            if db.get_bind().dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))
            lock_domains(db)
            yield db
    except (SQLAlchemyError, ValueError, OverflowError, RuntimeError):
        raise DomainError("sla_unavailable", "SLA service unavailable", 503) from None


def audit(db, actor, gid, action, reason, correlation):
    return append_audit(
        db,
        AuditInput(
            "HUMAN", actor, "sla." + action, "grievance", gid, "succeeded", reason, str(correlation)
        ),
    )


def mandate(db, actor, dep, op):
    if (
        not authorize(db, actor, "grievance.update_department", department_id=dep).allowed
        or db.scalar(
            select(SlaMandate)
            .where(
                SlaMandate.actor_id == actor,
                SlaMandate.department_id == dep,
                SlaMandate.operation == op,
            )
            .with_for_update(read=True)
        )
        is None
    ):
        raise DomainError("permission_denied", "SLA authority required", 403)


def chronology(db, row, now):
    draft = db.get(GrievanceDraft, row.source_draft_id)
    events = db.scalars(
        select(GrievanceStatusEvent)
        .where(GrievanceStatusEvent.grievance_id == row.id)
        .order_by(GrievanceStatusEvent.created_at, GrievanceStatusEvent.id)
        .limit(513)
    ).all()
    if not events or len(events) > 512:
        return None, None, None
    initial = events[0]
    if (
        initial.previous_status is not None
        or (initial.new_status, initial.reason_code)
        not in {
            ("registered", "registered"),
            ("routed", "routed"),
            ("awaiting_human_review", "review_required"),
        }
        or initial.actor_id != row.owner_id
        or initial.actor_type != "HUMAN"
        or initial.created_at < draft.confirmed_at
        or initial.created_at > now
    ):
        return None, None, None
    previous = initial
    resolved = None
    for item in events[1:]:
        if (
            item.previous_status != previous.new_status
            or item.created_at <= previous.created_at
            or item.created_at > now
        ):
            return None, None, None
        if item.new_status == "resolved":
            if item.reason_code != "resolved":
                return None, None, None
            resolved = item.created_at
        elif item.new_status != "closed":
            resolved = None
        previous = item
    if previous.new_status != row.status or (
        row.status in {"resolved", "closed"} and resolved is None
    ):
        return None, None, None
    return initial.created_at, resolved, previous.id


def latest_adjustment(db, gid):
    return db.scalar(
        select(SlaAdjustment)
        .where(SlaAdjustment.grievance_id == gid)
        .order_by(SlaAdjustment.version.desc())
        .limit(1)
    )


def reason_for(view):
    if view.observed.state == "breached":
        return "actual_breach"
    if view.risk.band == "high" and view.observed.resolution_seconds is None:
        return "elevated_risk"
    return None


def basis(view, dep):
    # Clock ticks alone do not open new proposals. Recheck current risk eligibility at decision time.
    fields = (
        dep,
        view.grievance_version,
        view.last_event_id,
        view.lifecycle_status,
        view.policy.version if view.policy else None,
        view.adjustment_version,
        view.observed.deadline,
        view.observed.state,
        view.risk.band,
        view.risk.scoring_version,
        sorted((k, v) for k, v in view.risk.factors.items() if k != "time_consumed"),
        sorted(view.risk.priority_signals.items()),
        reason_for(view),
    )
    return sha256(repr(fields).encode()).hexdigest()


def alert_types(view):
    result = set()
    if view.observed.state == "insufficient_information":
        result.add("policy_unavailable")
    if view.observed.state == "approaching_deadline":
        result.add("approaching_deadline")
    if view.observed.state == "breached":
        result.add("actual_breach")
    if view.risk.band == "high" and view.observed.state != "breached":
        result.add("elevated_risk")
    return result


def severity(kind):
    if kind == "actual_breach":
        return "urgent"
    return "info" if kind == "policy_unavailable" else "warning"


def _parse_saved_policy(saved: SlaClock, row: Grievance) -> Policy | None:
    raw = saved.policy
    if not isinstance(raw, dict):
        return None
    try:
        return Policy.model_validate(raw)
    except ValueError:
        if not row.category_id or not row.department_id:
            return None
        days = raw.get("days") or raw.get("sla_days") or 5
        prio = raw.get("priority") or "MEDIUM"
        try:
            return Policy(
                category_id=UUID(row.category_id),
                department_id=UUID(row.department_id),
                version="category-master-v1",
                days=max(1, min(3650, int(days))),
                priority=prio if prio in ("LOW", "MEDIUM", "HIGH", "CRITICAL") else "MEDIUM",
                effective_from=saved.registration,
                provenance="provisional_category_master",
            )
        except (TypeError, ValueError):
            return None


class SlaService:
    def __init__(
        self,
        sessions,
        *,
        policies: tuple[Policy, ...] = (),
        clock: Callable[[], datetime] | None = None,
        history: History | None = None,
        signals=None,
        risk: RiskEngine | None = None,
    ):
        self.sessions = sessions
        self.policies = policies
        self.clock = clock or (lambda: datetime.now(UTC))
        self.history = history
        self.signals = signals
        self.risk = risk or Baseline()

    def _policy(self, db, row, start):
        original = db.get(GrievanceDraft, row.source_draft_id).proposed_category_id
        if not original or original != row.category_id:
            return None
        cat = db.get(Category, original)
        choices = [
            p
            for p in self.policies
            if str(p.category_id) == original
            and str(p.department_id) == cat.responsible_department_id
            and p.effective_from <= start
            and (p.effective_until is None or start < p.effective_until)
        ]
        if len(choices) != 1:
            return None
        p = choices[0]
        src = cat.source_payload
        if not isinstance(src, dict) or (src.get("category_id"), src.get("default_priority")) != (
            cat.external_id,
            p.priority,
        ):
            return None
        if (
            src.get("responsible_department_id")
            != db.get(Department, cat.responsible_department_id).external_id
        ):
            return None
        days = src.get("sla_days")
        if (
            not isinstance(days, str)
            or not days.isascii()
            or not days.isdigit()
            or len(days) > 8
            or int(days) != p.days
        ):
            return None
        return p

    def _view(self, db, actor, gid, now, *, bind=False):
        staff_scope(db, actor, UUID(gid))
        row = db.get(Grievance, gid)
        start, resolution, last_event_id = chronology(db, row, now)
        saved = db.get(SlaClock, gid)
        policy = _parse_saved_policy(saved, row) if saved else None
        if start is not None and saved is None and bind:
            policy = self._policy(db, row, start)
            if policy:
                saved = SlaClock(
                    grievance_id=gid,
                    registration=start,
                    original_deadline=start + timedelta(days=policy.days),
                    policy=policy.model_dump(mode="json"),
                )
                db.add(saved)
                db.flush()
        adjustment = latest_adjustment(db, gid) if saved else None
        observed = (
            Deadline(
                registration=saved.registration,
                original_deadline=saved.original_deadline,
                deadline=adjustment.deadline if adjustment else saved.original_deadline,
            )
            if saved
            else Deadline()
        )
        if saved and policy and start == saved.registration and row.status in policy.applicable_states:
            observed = deadline(
                start,
                saved.original_deadline,
                adjustment.deadline if adjustment else saved.original_deadline,
                now,
                resolution,
            )
        history = None
        signals = Signals()
        if observed.consumption is not None:
            if self.history is not None:
                history = summarize(
                    self.history.current(UUID(row.department_id), UUID(row.category_id), now),
                    department=UUID(row.department_id),
                    category=UUID(row.category_id),
                    at=now,
                    provenance="fictional-reviewed-v1",
                )
            if self.signals is not None:
                signals = Signals.model_validate(self.signals(gid, row.version))
        return View(
            grievance_id=gid,
            reference=row.reference,
            lifecycle_status=row.status,
            last_event_id=last_event_id,
            grievance_version=row.version,
            policy=policy,
            adjustment_version=adjustment.version if adjustment else 0,
            observed=observed,
            history=history,
            risk=self.risk.assess(observed, policy, row.status, signals, history),
            evaluated_at=now,
        )

    def view(self, actor, gid):
        with transaction(self.sessions) as db:
            return self._view(db, actor, gid, utc(self.clock()))

    def _refresh(self, db, actor, gid, now, correlation):
        view = self._view(db, actor, gid, now, bind=True)
        dep = db.get(Grievance, gid).department_id
        assessment = SlaAssessment(
            grievance_id=gid,
            department_id=dep,
            snapshot=view.model_dump(mode="json"),
            audit_id=audit(db, actor, gid, "refresh", "assessment_recorded", correlation).id,
        )
        db.add(assessment)
        db.flush()
        kinds = alert_types(view)
        reason = reason_for(view)
        proposal = None
        if reason:
            key = basis(view, dep)
            proposal = db.scalar(
                select(SlaProposal).where(SlaProposal.grievance_id == gid, SlaProposal.basis == key)
            )
            if proposal is None:
                proposal = SlaProposal(
                    grievance_id=gid,
                    department_id=dep,
                    basis=key,
                    assessment_id=assessment.id,
                    reason=reason,
                    state="pending",
                    version=1,
                )
                db.add(proposal)
                db.flush()
            if proposal.state == "pending":
                kinds.add("escalation_review")
        active = db.scalars(
            select(SlaAlert).where(SlaAlert.grievance_id == gid, SlaAlert.active_slot == 1)
        ).all()
        for item in active:
            prior = View.model_validate(db.get(SlaAssessment, item.assessment_id).snapshot)
            if (
                item.department_id != dep
                or item.kind not in kinds
                or prior.grievance_version != view.grievance_version
                or prior.adjustment_version != view.adjustment_version
                or prior.last_event_id != view.last_event_id
                or prior.policy != view.policy
            ):
                item.active_slot = None
            else:
                kinds.remove(item.kind)
        db.flush()
        for kind in sorted(kinds):
            db.add(
                SlaAlert(
                    grievance_id=gid,
                    department_id=dep,
                    kind=kind,
                    active_slot=1,
                    assessment_id=assessment.id,
                )
            )
        return view, proposal

    def refresh(self, actor, gid, correlation):
        with transaction(self.sessions) as db:
            return self._refresh(db, actor, gid, utc(self.clock()), correlation)[0]

    def adjust(self, actor, gid, expected, proposal, correlation):
        """Internal operation. Approved adjustment policy must be effective now, in the server catalogue."""
        with transaction(self.sessions) as db:
            now = utc(self.clock())
            view = self._view(db, actor, gid, now)
            row = db.get(Grievance, gid)
            mandate(db, actor, row.department_id, "adjust")
            if (
                view.adjustment_version != expected
                or view.observed.state == "insufficient_information"
                or view.observed.resolution_seconds is not None
            ):
                raise stale()
            valid = [
                p
                for p in self.policies
                if p.version == proposal.policy_basis
                and p.category_id == view.policy.category_id
                and p.department_id == view.policy.department_id
                and p.effective_from <= now
                and (p.effective_until is None or now < p.effective_until)
            ]
            if len(valid) != 1:
                raise stale()
            due = view.observed.registration + timedelta(days=valid[0].days)
            if due == view.observed.deadline or (
                proposal.reason == "authorized_extension" and due < view.observed.deadline
            ):
                raise stale()
            event = audit(db, actor, gid, "adjust", proposal.reason, correlation)
            db.add(
                SlaAdjustment(
                    grievance_id=gid,
                    version=expected + 1,
                    deadline=due,
                    policy_basis=valid[0].version,
                    audit_id=event.id,
                )
            )
            db.flush()
            return self._view(db, actor, gid, now)

    def _proposal(self, row, view, db):
        state = row.state
        if state == "pending" and (
            row.basis != basis(view, db.get(Grievance, row.grievance_id).department_id)
            or not reason_for(view)
        ):
            state = "stale"
        return Proposal(
            id=row.id,
            grievance_id=row.grievance_id,
            version=row.version,
            state=state,
            reason=row.reason,
            snapshot=View.model_validate(db.get(SlaAssessment, row.assessment_id).snapshot),
        )

    def propose(self, actor, gid, correlation):
        with transaction(self.sessions) as db:
            view, row = self._refresh(db, actor, gid, utc(self.clock()), correlation)
            if row is None:
                raise stale()
            return self._proposal(row, view, db)

    def inspect(self, actor, pid):
        with transaction(self.sessions) as db:
            row = db.get(SlaProposal, pid)
            if row is None:
                raise hidden()
            view = self._view(db, actor, row.grievance_id, utc(self.clock()))
            if row.department_id != db.get(Grievance, row.grievance_id).department_id:
                raise hidden()
            return self._proposal(row, view, db)

    def review(self, actor, pid, verdict, correlation):
        with transaction(self.sessions) as db:
            row = db.get(SlaProposal, pid)
            if row is None:
                raise hidden()
            gid = row.grievance_id
            view = self._view(db, actor, gid, utc(self.clock()))
            dep = db.get(Grievance, gid).department_id
            if row.department_id != dep:
                raise hidden()
            mandate(db, actor, dep, "review")
            if self._proposal(row, view, db).state != "pending" or row.version != verdict.version:
                raise stale()
            accepted = verdict.decision == "accept"
            if accepted != (verdict.reason == "supervisor_review_needed"):
                raise DomainError("invalid_verdict", "Incompatible decision reason", 422)
            event = audit(db, actor, gid, "review", verdict.reason, correlation)
            written = db.execute(
                update(SlaProposal)
                .where(
                    SlaProposal.id == pid,
                    SlaProposal.version == verdict.version,
                    SlaProposal.state == "pending",
                )
                .values(
                    state="accepted" if accepted else "rejected",
                    version=verdict.version + 1,
                    decision_audit_id=event.id,
                )
            )
            if written.rowcount != 1:
                raise stale()
            db.execute(
                update(SlaAlert)
                .where(
                    SlaAlert.grievance_id == gid,
                    SlaAlert.kind == "escalation_review",
                    SlaAlert.active_slot == 1,
                )
                .values(active_slot=None)
            )
            if accepted:
                enqueue(db, gid, "escalation_approved", pid, str(correlation))
            return MockAction(
                proposal_id=pid,
                grievance_id=gid,
                action="mock_supervisor_review" if accepted else "no_action",
            )

    def alerts(self, actor, gid, limit, offset):
        if not 1 <= limit <= 50 or not 0 <= offset <= 10000:
            raise DomainError("invalid_page", "Invalid page", 422)
        with transaction(self.sessions) as db:
            view = self._view(db, actor, gid, utc(self.clock()))
            dep = db.get(Grievance, gid).department_id
            kinds = alert_types(view)
            if reason_for(view) and db.scalar(
                select(SlaProposal.id).where(
                    SlaProposal.grievance_id == gid,
                    SlaProposal.basis == basis(view, dep),
                    SlaProposal.state == "pending",
                )
            ):
                kinds.add("escalation_review")
            rows = db.scalars(
                select(SlaAlert)
                .where(
                    SlaAlert.grievance_id == gid,
                    SlaAlert.department_id == dep,
                    SlaAlert.active_slot == 1,
                    SlaAlert.kind.in_(kinds),
                )
                .order_by(SlaAlert.id)
                .limit(limit)
                .offset(offset)
            )
            result = []
            for row in rows:
                snapshot = View.model_validate(db.get(SlaAssessment, row.assessment_id).snapshot)
                if (
                    snapshot.grievance_version,
                    snapshot.adjustment_version,
                    snapshot.last_event_id,
                    snapshot.policy,
                ) != (
                    view.grievance_version,
                    view.adjustment_version,
                    view.last_event_id,
                    view.policy,
                ):
                    continue
                result.append(
                    Alert(
                        id=row.id,
                        grievance_id=gid,
                        reference=view.reference,
                        kind=row.kind,
                        severity=severity(row.kind),
                        review_state="open",
                        created_at=snapshot.evaluated_at,
                        policy_version=snapshot.policy.version if snapshot.policy else None,
                    )
                )
            return tuple(result)

    def _department_ids(self, db, actor, dep, limit, offset):
        if not 1 <= limit <= 50 or not 0 <= offset <= 10000:
            raise ValueError("Invalid page")
        if not authorize(db, actor, "grievance.read_department", department_id=dep).allowed:
            raise hidden()
        return db.scalars(
            select(Grievance.id)
            .where(Grievance.department_id == dep)
            .order_by(Grievance.id)
            .limit(limit)
            .offset(offset)
        ).all()

    def department(self, actor, dep, limit, offset, *, refresh=False, correlation=None):
        """An explicit bounded batch; evaluate only this page under current staff authority."""
        with transaction(self.sessions) as db:
            now = utc(self.clock())
            items = []
            for gid in self._department_ids(db, actor, dep, limit, offset):
                try:
                    view = (
                        self._refresh(db, actor, gid, now, correlation)[0]
                        if refresh
                        else self._view(db, actor, gid, now)
                    )
                except DomainError as exc:
                    if exc.status_code != 404:
                        raise
                    continue
                items.append(view)
            return summary(items, "authorized_page")

    def monitor_page(self, actor, dep, correlation, *, after=None):
        """Refresh one page of active cases, with the same visibility checks as the desk."""
        with transaction(self.sessions) as db:
            if not authorize(db, actor, "grievance.read_department", department_id=dep).allowed:
                raise hidden()
            query = (
                select(Grievance.id)
                .where(
                    Grievance.department_id == dep,
                    Grievance.status.in_(("routed", "in_progress", "reopened")),
                )
                .order_by(Grievance.id)
                .limit(51)
            )
            if after is not None:
                query = query.where(Grievance.id > after)
            ids = db.scalars(query).all()
            now = utc(self.clock())
            items = []
            for gid in ids[:50]:
                try:
                    items.append(self._refresh(db, actor, gid, now, correlation)[0])
                except DomainError as exc:
                    if exc.status_code != 404:
                        raise
            return summary(items, "authorized_page"), ids[49] if len(ids) > 50 else None

    def group(self, actor, group_id):
        with transaction(self.sessions) as db:
            group = DuplicateService(self.sessions).visible_group(db, actor, group_id)
            ids = (
                [m.grievance_id for m in group.members]
                if isinstance(group, ReviewedGroup)
                else group.members
            )
            now = utc(self.clock())
            return summary([self._view(db, actor, str(gid), now) for gid in ids], "reviewed_roster")


def summary(items, scope):
    items.sort(
        key=lambda v: (
            v.risk.priority_score is None,
            -(v.risk.priority_score or 0),
            str(v.grievance_id),
        )
    )
    return Summary(
        items=tuple(items), counts=dict(Counter(v.observed.state for v in items)), scope=scope
    )
