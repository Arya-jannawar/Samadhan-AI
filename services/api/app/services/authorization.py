"""Database-backed, deny-by-default authorization primitives.

Resource owners and departments must come from an authoritative server-side loader.
No endpoint should pass a client-provided owner or department as evidence.
"""

import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import request_correlation_id
from app.models import Department, Permission, Role, RolePermission, User, UserRole

PERMISSION_SCOPES = {
    "grievance.create_own": "global",
    "grievance.read_own": "owner",
    "grievance.read_department": "department",
    "grievance.update_department": "department",
    "department.manage_assignments": "department",
    "system.manage_configuration": "global",
    "audit.read": "global",
}
ROLE_PERMISSIONS = {
    "citizen": frozenset({"grievance.create_own", "grievance.read_own"}),
    "officer": frozenset({"grievance.read_department", "grievance.update_department"}),
    "department_admin": frozenset(
        {
            "grievance.read_department",
            "grievance.update_department",
            "department.manage_assignments",
        }
    ),
    "system_admin": frozenset({"system.manage_configuration", "audit.read"}),
}


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    reason: str


def _decision(allowed: bool, reason: str) -> AuthorizationDecision:
    logging.getLogger("app.authorization").info(
        "authorization_event",
        extra={
            "event_code": "authorization_allowed" if allowed else "authorization_denied",
            "reason_code": reason,
            "correlation_id": request_correlation_id.get(),
        },
    )
    return AuthorizationDecision(allowed, reason)


def authorize(
    session: Session,
    user_id: str,
    permission: str,
    *,
    department_id: str | None = None,
    owner_id: str | None = None,
) -> AuthorizationDecision:
    """Resolve current grants; arguments identifying a resource must be server-derived."""
    scope = PERMISSION_SCOPES.get(permission)
    if scope is None:
        return _decision(False, "unknown_permission")
    active = session.scalar(select(User.is_active).where(User.id == user_id))
    if active is not True:
        return _decision(False, "inactive_or_missing_user")
    if scope == "owner" and (not owner_id or owner_id != user_id):
        return _decision(False, "ownership_required")
    if scope != "owner" and owner_id is not None:
        return _decision(False, "scope_incompatible")
    if scope == "department":
        if not department_id:
            return _decision(False, "department_required")
        if session.scalar(select(Department.id).where(Department.id == department_id)) is None:
            return _decision(False, "department_invalid")
    elif department_id is not None:
        return _decision(False, "scope_incompatible")
    query = (
        select(Permission.id)
        .select_from(UserRole)
        .join(Role, (UserRole.role_id == Role.id) & (UserRole.scope_type == Role.scope_type))
        .join(RolePermission, RolePermission.role_id == Role.id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(
            UserRole.user_id == user_id,
            Permission.code == permission,
            Role.code.in_(
                [
                    role
                    for role, permissions in ROLE_PERMISSIONS.items()
                    if permission in permissions
                ]
            ),
        )
    )
    if scope == "department":
        query = query.where(
            UserRole.scope_type == "department", UserRole.department_id == department_id
        )
    else:
        query = query.where(UserRole.scope_type == "global", UserRole.department_id.is_(None))
    return (
        _decision(True, "permission_granted")
        if session.scalar(query.limit(1))
        else _decision(False, "permission_denied")
    )
