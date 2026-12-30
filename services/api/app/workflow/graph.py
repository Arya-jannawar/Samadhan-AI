"""An ephemeral LangGraph topology. Only primitives reach the checkpoint serializer."""

from datetime import UTC, datetime

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.core.errors import DomainError
from app.workflow.contracts import Event, EventSink, ProjectionWithheld, State


def wait_for(gate, **fields):
    return dict(node="human", gate=gate, outcome="waiting", **fields)


def done(outcome):
    return dict(node="finish", gate=None, outcome=outcome)


def build(tools, emit: EventSink, *, saver=None):
    def privacy(s):
        f = tools.facts(s)
        if f.get("registered"):
            return f | done("registered")
        if not f["approved_policy"]:
            gate = f.get("gate")
            if gate:
                return f | wait_for(gate)
            if s["kind"] == "draft":
                return f | dict(
                    node="intake",
                    outcome="running",
                    gate=None,
                )
            return f | wait_for("classification_review")
        if f.get("gate") == "confirmation":
            return f | wait_for("confirmation")
        return f | dict(
            node="intake" if s["kind"] == "draft" else "rag", outcome="running", gate=None
        )

    def intake(s):
        try:
            question = tools.intake(s)
        except ProjectionWithheld:
            return wait_for("classification_review")
        if question:
            return wait_for("clarification", question=question)
        return dict(node="classification", question=None)

    def classification(s):
        return wait_for("confirmation" if tools.classified(s) else "classification_review")

    def rag(s):
        return tools.historical(s) | dict(node="duplicate")

    def duplicate(s):
        ranking = tools.related(s)
        if ranking.candidates:
            pair = ranking.candidates[0]
            return wait_for(
                "duplicate_review",
                proposal=str(pair.pair_id),
                proposal_version=pair.version,
                duplicate_outcome=ranking.status,
            )
        return dict(node="sla", duplicate_outcome=ranking.status)

    def sla(s):
        state, proposal = tools.timing(s)
        if proposal:
            return wait_for(
                "escalation_review",
                deadline_state=state,
                proposal=str(proposal.id),
                proposal_version=proposal.version,
            )
        outcome = (
            "unavailable"
            if state == "insufficient_information"
            and s.get("duplicate_outcome") == "unavailable"
            and s.get("advisory_status") == "unavailable"
            else "advisory"
        )
        return done(outcome) | dict(deadline_state=state)

    def human(s):
        # Only this fixed code crosses the checkpoint. Tokens and answers stay in the service call.
        decision = interrupt(s["gate"])
        if decision == "cancel":
            return done("cancelled")
        count = s["decisions"] + 1
        if count >= 8:
            return done("budget_exhausted")
        if s["gate"] == "duplicate_review":
            target = "sla"
        elif s["gate"] == "escalation_review":
            return done("advisory")
        else:
            target = "privacy"
        return dict(
            node=target,
            decisions=count,
            gate=None,
            outcome="running",
            proposal=None,
            proposal_version=None,
        )

    def wrap(name, fn):
        def invoke(s):
            start = datetime.now(UTC)
            try:
                if name not in ("privacy", "human"):
                    f = tools.facts(s)
                    if f["resource_version"] != s["resource_version"]:
                        raise DomainError("workflow_conflict", "Workflow context changed", 409)
                    draft_intake = s["kind"] == "draft" and name in ("intake", "classification")
                    if not draft_intake and not f["approved_policy"]:
                        raise DomainError("workflow_conflict", "Workflow context changed", 409)
                    if (
                        s["kind"] == "draft"
                        and f["approved_policy"]
                        and (f["category"], f["department"])
                        != (s.get("category"), s.get("department"))
                    ):
                        raise DomainError("workflow_conflict", "Workflow context changed", 409)
                output = fn(s)
            except DomainError as exc:
                outcome = {401: "denied", 403: "denied", 404: "denied", 409: "conflict"}.get(
                    exc.status_code, "unavailable"
                )
                output = done(outcome) | {
                    "error": {
                        "denied": "permission_denied",
                        "conflict": "stale_version",
                        "unavailable": "dependency_unavailable",
                    }[outcome]
                }
            except TimeoutError:
                output = (
                    dict(node=name, retry=1)
                    if name in ("intake", "classification") and s["retry"] == 0
                    else done("unavailable") | {"error": "provider_timeout"}
                )
            except (ValueError, TypeError):
                output = (
                    done("unavailable") | {"error": "invalid_structured_output"}
                    if name in {"intake", "classification"}
                    else done("reconcile") | {"error": "transaction_uncertain"}
                )
            except Exception:  # Sanitize adapter failures before LangGraph can serialize them.
                output = (
                    done("reconcile") | {"error": "transaction_uncertain"}
                    if name in ("rag", "duplicate", "sla")
                    else done("unavailable") | {"error": "dependency_unavailable"}
                )
            emit(
                Event(
                    run=s["run"],
                    correlation=s["correlation"],
                    node=name,
                    reason=output.get("gate"),
                    execution=(
                        "provider_configured"
                        if name in {"intake", "classification"} and tools.provider is not None
                        else "local"
                    ),
                    started=start,
                    tool={
                        "privacy": "current_scope",
                        "intake": "structured_extraction"
                        if tools.provider is not None
                        else "local_extraction",
                        "classification": "category_check",
                        "rag": "recommendation_receipt",
                        "duplicate": "duplicate_detection",
                        "sla": "sla_assessment",
                    }[name],
                    error=output.get("error"),
                    finished=datetime.now(UTC),
                    handoff=output["node"],
                    outcome=output.get("outcome", "running"),
                    retry=output.get("retry", s["retry"]),
                )
            )
            return output

        return invoke

    graph = StateGraph(State)
    edges = {
        "privacy": ["intake", "rag", "human", "finish"],
        "intake": ["intake", "classification", "human", "finish"],
        "classification": ["classification", "human", "finish"],
        "rag": ["duplicate", "finish"],
        "duplicate": ["human", "sla", "finish"],
        "sla": ["human", "finish"],
    }
    for name, fn in (
        ("privacy", privacy),
        ("intake", intake),
        ("classification", classification),
        ("rag", rag),
        ("duplicate", duplicate),
        ("sla", sla),
    ):
        graph.add_node(name, wrap(name, fn))
        graph.add_conditional_edges(name, lambda s: s["node"], {x: x for x in edges[name]})
    # LangGraph's interruption signal is not an application failure.
    graph.add_node("human", human)
    graph.add_conditional_edges(
        "human", lambda s: s["node"], {x: x for x in ("privacy", "sla", "finish")}
    )
    graph.add_node("finish", lambda _: {})
    graph.add_edge("finish", END)
    graph.add_edge(START, "privacy")
    if saver is None:
        saver = InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=[]))
    return graph.compile(checkpointer=saver), saver
