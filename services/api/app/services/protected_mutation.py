"""Transaction-owning pattern for future trusted, database-only mutation services.

Callbacks are application code, not client input. They must use the supplied session,
load authoritative state, avoid independent commits and perform no external side effects.
"""

from collections.abc import Callable
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.services.audit import AuditInput, append_audit
from app.services.authorization import PERMISSION_SCOPES, authorize


def execute_protected_mutation(
    session: Session,
    *,
    actor_id: str,
    permission: str,
    load_resource: Callable[[Session], Any],
    check_resource: Callable[[Session, Any], bool],
    mutate: Callable[[Session, Any], Any],
) -> Any:
    """Own one transaction and fail closed on any authorization, mutation or audit error."""
    if session.in_transaction():
        raise DomainError(
            "mutation_transaction_active", "A transaction-free session is required", 409
        )

    def reject_callback_commit(_session: Session) -> None:
        raise RuntimeError("Protected callbacks cannot commit the transaction")

    try:
        with session.begin():
            event.listen(session, "before_commit", reject_callback_commit)
            try:
                resource = load_resource(session)
                if resource is None or check_resource(session, resource) is not True:
                    raise DomainError("resource_denied", "Resource unavailable", 403)
                scope = PERMISSION_SCOPES.get(permission)
                decision = authorize(
                    session,
                    actor_id,
                    permission,
                    department_id=getattr(resource, "department_id", None)
                    if scope == "department"
                    else None,
                    owner_id=getattr(resource, "owner_id", None) if scope == "owner" else None,
                )
                if not decision.allowed:
                    raise DomainError("mutation_denied", "Permission denied", 403)
                result = mutate(session, resource)
                append_audit(
                    session,
                    AuditInput(
                        actor_type="HUMAN",
                        actor_id=actor_id,
                        action="protected.mutation",
                        target_type="grievance",
                        target_id=getattr(resource, "id", None),
                        outcome="succeeded",
                        reason_code="mutation_completed",
                    ),
                )
            finally:
                event.remove(session, "before_commit", reject_callback_commit)
    except DomainError as exc:
        if exc.code in {"resource_denied", "mutation_denied"}:
            # The mutation transaction has rolled back; persist denial separately.
            with session.begin():
                append_audit(
                    session,
                    AuditInput(
                        actor_type="HUMAN",
                        actor_id=actor_id,
                        action="authorization.check",
                        target_type="grievance",
                        target_id="unresolved",
                        outcome="denied",
                        reason_code="permission_denied",
                    ),
                )
        raise
    return result
