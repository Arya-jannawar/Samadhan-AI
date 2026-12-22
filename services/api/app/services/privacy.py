"""Fail-closed privacy boundary for fixed category-policy metadata only.

No grievance text, personal data, user-provided metadata or ORM objects reach a provider.
Callers must supply authenticated actor IDs; category IDs are not evidence that any
grievance belongs to a category. No actual grievance/provider integration exists.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.core.policy import PrivacyDecision, evaluate_privacy_policy
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize


@dataclass(frozen=True)
class ProviderDecision:
    allowed: bool
    reason: str
    privacy: PrivacyDecision
    provider_result: "ProviderResult | None" = None
    execution_status: Literal["not_invoked", "succeeded", "failed", "invalid_output"] = (
        "not_invoked"
    )


@dataclass(frozen=True)
class ProviderResult:
    acknowledged: bool


def _canonical_uuid(value: object) -> bool:
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except (ValueError, TypeError, AttributeError):
        return False


def _flag(value: object) -> bool | None:
    if type(value) is bool:
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    return None


def load_category_policy(
    session: Session, category_id: object
) -> tuple[PrivacyDecision, str | None]:
    """Read raw policy flags from the authoritative category table; malformed values deny."""
    if not _canonical_uuid(category_id):
        return evaluate_privacy_policy(is_sensitive=None, is_identity_hiding=None), None
    row = session.execute(
        text(
            "SELECT is_sensitive, is_identity_hiding, responsible_department_id FROM categories WHERE id = :id"
        ),
        {"id": category_id},
    ).first()
    if row is None:
        return evaluate_privacy_policy(is_sensitive=None, is_identity_hiding=None), None
    return evaluate_privacy_policy(
        is_sensitive=_flag(row[0]), is_identity_hiding=_flag(row[1])
    ), row[2]


def project_view(
    data: Mapping[str, object],
    audience: str,
    *,
    authorized: bool = False,
    actor_id: str | None = None,
    owner_id: str | None = None,
) -> dict[str, object]:
    """Conservative projection; authorization must be established by trusted backend code.

    No identity, free text, precise location, nested data or source payload is projected.
    """
    if audience not in {"citizen", "staff", "public", "provider"}:
        raise ValueError("Unknown audience")
    if audience in {"citizen", "staff"} and authorized is not True:
        raise PermissionError("Authorized audience required")
    if audience == "citizen" and (not _canonical_uuid(actor_id) or actor_id != owner_id):
        raise PermissionError("Citizen ownership required")
    status = data.get("status")
    return (
        {"status": status}
        if isinstance(status, str)
        and status in {"registered", "routed", "in_progress", "resolved", "closed", "reopened"}
        else {}
    )


def invoke_provider(
    session: Session,
    *,
    actor_id: str,
    category_id: object,
    payload: object,
    provider: Callable[[dict[str, object]], Any],
) -> ProviderDecision:
    """Own a fresh decision transaction; persist decisions before invoking the callback.

    A denied decision commits its audit separately from any future business mutation.
    This boundary cannot run inside a caller transaction; use a fresh session after
    rolling back unrelated failed work. Audit errors propagate and block the callback.
    """
    if session.in_transaction():
        raise DomainError(
            "privacy_transaction_active", "A transaction-free session is required", 409
        )
    if not _canonical_uuid(actor_id):
        raise DomainError("privacy_actor_invalid", "Invalid actor", 400)

    def check_and_audit() -> tuple[PrivacyDecision, bool, str]:
        privacy, department_id = load_category_policy(session, category_id)
        permission = authorize(
            session, actor_id, "grievance.read_department", department_id=department_id
        )
        safe_payload = type(payload) is dict and not payload
        allowed = permission.allowed and privacy.external_processing_allowed and safe_payload
        reason = (
            "policy_permitted"
            if allowed
            else "permission_denied"
            if not permission.allowed
            else "policy_denied"
            if not privacy.external_processing_allowed
            else "payload_disallowed"
        )
        target_id = (
            category_id
            if department_id is not None and _canonical_uuid(category_id)
            else "unresolved"
        )
        append_audit(
            session,
            AuditInput(
                actor_type="HUMAN",
                actor_id=actor_id,
                action="authorization.check",
                target_type="category",
                target_id=target_id,
                outcome="allowed" if permission.allowed else "denied",
                reason_code="permission_granted" if permission.allowed else "permission_denied",
            ),
        )
        append_audit(
            session,
            AuditInput(
                actor_type="HUMAN",
                actor_id=actor_id,
                action="privacy.provider_access",
                target_type="category",
                target_id=target_id,
                outcome="allowed" if allowed else "denied",
                reason_code=reason,
            ),
        )
        return privacy, allowed, reason

    with session.begin():
        privacy, allowed, reason = check_and_audit()
    if not allowed:
        return ProviderDecision(False, reason, privacy)
    # A fresh transaction narrows, but cannot remove, the gap before external execution.
    with session.begin():
        privacy, allowed, reason = check_and_audit()
    if not allowed:
        return ProviderDecision(False, reason, privacy)
    try:
        raw = provider(
            {"schema_version": 1, "data_type": "category_policy", "policy_class": "non_sensitive"}
        )
    except Exception:
        return ProviderDecision(True, reason, privacy, execution_status="failed")
    if type(raw) is not dict or set(raw) != {"acknowledged"} or raw["acknowledged"] is not True:
        return ProviderDecision(True, reason, privacy, execution_status="invalid_output")
    return ProviderDecision(True, reason, privacy, ProviderResult(acknowledged=True), "succeeded")
