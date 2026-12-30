"""Single-process, bounded human-interruption registry for isolated composition."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import RLock
from time import monotonic
from uuid import UUID, uuid4

from langgraph.types import Command
from langsmith import tracing_context

from app.core.errors import DomainError
from app.core.logging import request_correlation_id
from app.services.grievance_draft import inaccessible
from app.workflow.contracts import Event, PublicStatus, State
from app.workflow.graph import build
from app.workflow.tools import conflict

DECISIONS = {
    "clarification": {"clarify", "recheck"},
    "confirmation": {"confirm", "recheck"},
    "sensitive_review": {"recheck"},
    "classification_review": {"recheck"},
    "duplicate_review": {"defer", "review_duplicate"},
    "escalation_review": {"defer", "review_escalation"},
}


@dataclass
class Entry:
    state: State
    expires: float
    revision: int = 1
    ticket: UUID | None = None
    result: str | None = None
    source_department: str | None = None
    events: list[Event] = field(default_factory=list)


class WorkflowRuntime:
    """One instance per isolated application. A checkpoint ID is never a caller capability."""

    def __init__(self, tools, *, clock=monotonic):
        self.tools = tools
        self.clock = clock
        self.lock = RLock()
        self.entries = {}
        self.dropped_events = 0
        self.event_counts = Counter()
        self.graph, self.saver = build(tools, self._event)

    def _event(self, event):
        try:
            row = self.entries[event.run]
            row.events.append(event)
            self.event_counts[event.node, event.outcome] += 1
        except Exception:
            # Business services own their transactional audits. A lost trace is diagnostic.
            self.dropped_events += 1
        else:
            try:
                from app.observability.langfuse_sink import observe_workflow_event

                observe_workflow_event(event)
            except Exception:
                pass

    def telemetry(self):
        """Process-local aggregate for offline inspection. No case or actor identifiers."""
        with self.lock:
            return {
                "dropped_events": self.dropped_events,
                "counts": [
                    {"node": node, "outcome": outcome, "count": count}
                    for (node, outcome), count in sorted(self.event_counts.items())
                ],
            }

    def _prune(self):
        for key, entry in list(self.entries.items()):
            if self.clock() >= entry.expires:
                self.saver.delete_thread(str(key))
                del self.entries[key]

    def _access(self, actor, key):
        self._prune()
        row = self.entries.get(key)
        if row is None or row.state["actor"] != str(actor):
            raise inaccessible()
        facts = self.tools.facts(row.state)
        if row.source_department and row.state["kind"] == "grievance" and (
            row.source_department != facts.get("department")
        ):
            raise inaccessible()
        if row.state.get("gate") in ("clarification", "confirmation") and (
            not facts["approved_policy"]
            or facts["resource_version"] != row.state["resource_version"]
        ):
            raise conflict()
        if row.state.get("gate") in ("duplicate_review", "escalation_review"):
            if facts["resource_version"] != row.state["resource_version"]:
                raise conflict()
            self.tools.check_proposal(row.state)
        return row

    def _status(self, row):
        s = row.state
        return PublicStatus(
            run=s["run"],
            revision=row.revision,
            outcome=s["outcome"],
            error=s.get("error"),
            gate=s.get("gate"),
            interrupt_id=row.ticket,
            resource_version=s.get("resource_version"),
            result=row.result,
            registered_grievance=s.get("registered") if s["outcome"] == "registered" else None,
            historical_outcome=s.get("advisory_status"),
            duplicate_outcome=s.get("duplicate_outcome"),
            deadline_state=s.get("deadline_state"),
            target=s.get("question")
            if s.get("gate") == "clarification"
            else s.get("proposal")
            if s.get("gate") in {"duplicate_review", "escalation_review"}
            else None,
            target_version=s.get("proposal_version")
            if s.get("gate") in {"duplicate_review", "escalation_review"}
            else None,
        )

    def _invoke(self, row, arg):
        key = row.state["run"]
        cfg = {"configurable": {"thread_id": key}, "recursion_limit": 20, "callbacks": []}
        try:
            with tracing_context(enabled=False):
                self.graph.invoke(arg, cfg)
                snapshot = self.graph.get_state(cfg)
            row.state = dict(snapshot.values)
            row.ticket = uuid4() if snapshot.interrupts else None
        except Exception:
            # Library execution or commit acknowledgement failed. Never replay a writer.
            row.state.update(outcome="reconcile", gate=None, error="transaction_uncertain")
            row.ticket = None
        return self._status(row)

    def start(self, actor, request, correlation):
        with self.lock:
            self._prune()
            if len(self.entries) >= 128:
                raise DomainError("workflow_capacity", "Workflow unavailable", 503)
            key = uuid4()
            state = State(
                schema_version=1,
                run=str(key),
                actor=str(actor),
                resource=str(request.resource),
                kind=request.kind,
                correlation=str(UUID(str(correlation))),
                node="privacy",
                outcome="running",
                decisions=0,
                retry=0,
            )
            facts = self.tools.facts(state)
            row = Entry(state, self.clock() + 900, source_department=facts.get("department"))
            self.entries[key] = row
            return self._invoke(row, state)

    def status(self, actor, key):
        with self.lock:
            return self._status(self._access(actor, key))

    def events(self, actor, key):
        with self.lock:
            return tuple(self._access(actor, key).events)

    def owned_case_runs(self, actor, department):
        """Discover current, retained officer runs without exposing another actor's drafts."""
        with self.lock:
            self._prune()
            items = []
            for key, entry in reversed(tuple(self.entries.items())):
                if (entry.state["actor"] != str(actor) or entry.state["kind"] != "grievance"
                        or entry.source_department != department):
                    continue
                try:
                    self._access(actor, key)
                except DomainError as exc:
                    if exc.status_code not in (403, 404, 409):
                        raise
                    continue
                items.append(dict(run=key, resource=entry.state["resource"],
                                  outcome=entry.state["outcome"], gate=entry.state.get("gate"),
                                  started=entry.events[0].started if entry.events else None))
            return items

    def case_events(self, resource, department, correlation):
        """Caller holds current case and audit authority. Never include draft runs."""
        with self.lock:
            self._prune()
            events = (
                event
                for entry in self.entries.values()
                if entry.source_department == str(department)
                and entry.state["kind"] == "grievance"
                and entry.state["resource"] == str(resource)
                for event in entry.events
                if correlation is None or event.correlation == correlation
            )
            return sorted(events, key=lambda event: event.started)[-100:]

    def resume(self, actor, key, request):
        with self.lock:
            row = self._access(actor, key)
            s = row.state
            gate = s.get("gate")
            if (
                row.ticket != request.interrupt_id
                or row.revision != request.revision
                or gate not in DECISIONS
                or request.decision not in DECISIONS[gate] | {"cancel"}
            ):
                raise conflict()
            started = datetime.now(UTC)
            if s["decisions"] >= 7 and request.decision != "cancel":
                row.revision += 1
                row.ticket = None
                s.update(outcome="budget_exhausted", gate=None, error="budget_exhausted")
                return self._status(row)
            if request.decision not in {"cancel", "defer", "recheck"}:
                try:
                    token = request_correlation_id.set(s["correlation"])
                    try:
                        self.tools.apply(s, request)
                    finally:
                        request_correlation_id.reset(token)
                    row.result = {
                        "confirm": "registered",
                        "clarify": "clarified",
                        "review_duplicate": "duplicate_reviewed",
                        "review_escalation": "escalation_reviewed",
                    }[request.decision]
                except Exception as exc:
                    if isinstance(exc, DomainError) and exc.status_code < 500:
                        raise
                    row.revision += 1
                    row.ticket = None
                    s.update(outcome="reconcile", gate=None, error="transaction_uncertain")
                    self._event(
                        Event(
                            run=key,
                            correlation=s["correlation"],
                            node="human",
                            execution="human",
                            reason=gate,
                            started=started,
                            finished=datetime.now(UTC),
                            handoff="end",
                            outcome="reconcile",
                            error="transaction_uncertain",
                            retry=s["retry"],
                        )
                    )
                    return self._status(row)
            row.revision += 1
            row.ticket = None
            decision_finished = datetime.now(UTC)
            result = self._invoke(row, Command(resume=request.decision))
            self._event(
                Event(
                    run=key,
                    correlation=s["correlation"],
                    node="human",
                    execution="human",
                    reason=gate,
                    started=started,
                    finished=decision_finished,
                    handoff=(
                        "finish"
                        if request.decision == "cancel" or gate == "escalation_review"
                        else "sla"
                        if gate == "duplicate_review"
                        else "privacy"
                    ),
                    outcome=result.outcome,
                    retry=s["retry"],
                    tool={
                        "confirm": "registration",
                        "clarify": "clarification",
                        "review_duplicate": "duplicate_decision",
                        "review_escalation": "escalation_decision",
                    }.get(request.decision),
                )
            )
            return result
