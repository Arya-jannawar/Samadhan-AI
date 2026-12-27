"""Prepare a local, allowlisted OTLP JSON span for a reviewed fictional event. No I/O."""

from datetime import UTC, datetime
from uuid import UUID

from app.workflow.contracts import Event


def prepare_span(event: Event, *, span_id: bytes):
    event = Event.model_validate(event.model_dump())
    if len(span_id) != 8 or not any(span_id) or event.run == UUID(int=0):
        raise ValueError("OTLP requires nonzero span and trace identifiers")

    def epoch_ns(stamp):
        if stamp.utcoffset() is None:
            raise ValueError("Timezone required")
        delta = stamp - datetime(1970, 1, 1, tzinfo=UTC)
        return (delta.days * 86400 + delta.seconds) * 10**9 + delta.microseconds * 1000

    start, finish = map(epoch_ns, (event.started, event.finished))
    if finish < start:
        raise ValueError("Invalid event interval")
    attrs = {
        "workflow.correlation": str(event.correlation),
        "workflow.execution": event.execution,
        "workflow.handoff": event.handoff,
        "workflow.outcome": event.outcome,
        "workflow.reason": event.reason,
        "workflow.tool": event.tool,
        "workflow.error": event.error,
    }
    span = {
        "traceId": event.run.hex,
        "spanId": span_id.hex(),
        "name": event.node,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(finish),
        "attributes": [
            {"key": k, "value": {"stringValue": v}} for k, v in attrs.items() if v is not None
        ],
    }
    return {
        "resourceSpans": [
            {"scopeSpans": [{"scope": {"name": "samadhan.offline"}, "spans": [span]}]}
        ]
    }
