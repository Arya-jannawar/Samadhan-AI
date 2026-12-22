"""Validated append-only service. Transaction ownership remains with the caller."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.logging import request_correlation_id
from app.models import AuditEvent

ACTION_CODES = {
    "authorization.check",
    "privacy.provider_access",
    "protected.mutation",
    "protected.replay",
}
REASON_CODES = {
    "permission_granted",
    "permission_denied",
    "policy_permitted",
    "policy_denied",
    "payload_disallowed",
    "mutation_completed",
    "request_replayed",
}
TARGET_TYPES = {"category", "grievance", "grievance_draft", "system"}


@dataclass(frozen=True)
class AuditInput:
    actor_type: str
    actor_id: str | None
    action: str
    target_type: str
    target_id: str
    outcome: str
    reason_code: str
    correlation_id: str | None = None
    model_id: str | None = None
    confidence: float | None = None


def _uuid(value: str | None) -> bool:
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except (ValueError, TypeError, AttributeError):
        return False


def append_audit(session: Session, item: AuditInput) -> AuditEvent:
    """Flush a validated event into the caller's active transaction; never commit or rollback."""
    if not session.in_transaction():
        raise RuntimeError("Audit requires a caller-owned active transaction")
    if any(
        type(value) is not str
        for value in (
            item.actor_type,
            item.action,
            item.target_type,
            item.target_id,
            item.outcome,
            item.reason_code,
        )
    ):
        raise ValueError("Invalid audit classification")
    if (
        item.actor_type not in {"HUMAN", "SYSTEM"}
        or (item.actor_type == "HUMAN" and not _uuid(item.actor_id))
        or (item.actor_type == "SYSTEM" and item.actor_id is not None)
    ):
        raise ValueError("Invalid audit actor")
    if item.model_id is not None or item.confidence is not None:
        raise ValueError("AI audit metadata requires a future trusted AI integration")
    if (
        item.action not in ACTION_CODES
        or item.target_type not in TARGET_TYPES
        or item.outcome not in {"allowed", "denied", "succeeded"}
        or item.reason_code not in REASON_CODES
    ):
        raise ValueError("Invalid audit classification")
    valid = {
        "authorization.check": {("allowed", "permission_granted"), ("denied", "permission_denied")},
        "privacy.provider_access": {
            ("allowed", "policy_permitted"),
            ("denied", "policy_denied"),
            ("denied", "permission_denied"),
            ("denied", "payload_disallowed"),
        },
        "protected.mutation": {("succeeded", "mutation_completed")},
        "protected.replay": {("succeeded", "request_replayed")},
    }
    if (item.outcome, item.reason_code) not in valid[item.action]:
        raise ValueError("Inconsistent audit outcome")
    if item.target_id != "unresolved" and not _uuid(item.target_id):
        raise ValueError("Invalid audit target")
    correlation = (
        item.correlation_id if item.correlation_id is not None else request_correlation_id.get()
    )
    if correlation is not None and not _uuid(correlation):
        raise ValueError("Invalid correlation identifier")
    event = AuditEvent(
        actor_type=item.actor_type,
        actor_id=item.actor_id,
        action=item.action,
        target_type=item.target_type,
        target_id=item.target_id,
        outcome=item.outcome,
        reason_code=item.reason_code,
        reason="structured_policy_event",
        correlation_id=correlation,
        created_at=datetime.now(UTC),
    )
    session.add(event)
    session.flush()
    return event
