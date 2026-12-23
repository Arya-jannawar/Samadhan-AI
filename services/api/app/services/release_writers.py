"""Internal SQL mutation boundaries. Call only after trusted administrative review."""

from sqlalchemy import select

from app.models import (
    ActorAuthorizationVersion,
    Category,
    Department,
    Grievance,
    GrievanceDraft,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.models.core import CategoryPolicyWrite
from app.services.authorization import ROLE_PERMISSIONS
from app.services.release_locks import actor_version, advance_domains, lock_domains, lock_rows


def set_account_active(db, actor_id, active: bool):
    if type(active) is not bool:
        raise ValueError("Expected boolean account status")
    lock_domains(db, shared=True)
    version = actor_version(db, actor_id)
    account = db.get(User, actor_id, populate_existing=True)
    if account.is_active != active:
        account.is_active = active
        version.version += 1
        db.flush()


def set_role_assignment(db, actor_id, role_id, department_id, *, granted: bool):
    if type(granted) is not bool:
        raise ValueError("Expected boolean grant decision")
    lock_domains(db, shared=True)
    version = actor_version(db, actor_id)
    role = db.get(Role, role_id, populate_existing=True)
    if role is None or (role.scope_type == "department") != (department_id is not None):
        raise ValueError("Incompatible role scope")
    if department_id is not None and db.get(Department, department_id) is None:
        raise ValueError("Unknown department")
    existing = db.scalar(
        select(UserRole).where(
            UserRole.user_id == actor_id,
            UserRole.role_id == role_id,
            UserRole.department_id == department_id,
        )
    )
    if (existing is not None) == granted:
        return
    if granted:
        db.add(
            UserRole(
                user_id=actor_id,
                role_id=role_id,
                department_id=department_id,
                scope_type=role.scope_type,
            )
        )
    else:
        db.delete(existing)
    version.version += 1
    db.flush()


def set_role_permission(db, role_id, permission_id, *, granted: bool):
    if type(granted) is not bool:
        raise ValueError("Expected boolean grant decision")
    domains = lock_domains(db)
    role = db.get(Role, role_id, populate_existing=True)
    permission = db.get(Permission, permission_id, populate_existing=True)
    if (
        role is None
        or permission is None
        or (granted and permission.code not in ROLE_PERMISSIONS.get(role.code, ()))
    ):
        raise ValueError("Unsupported permission mapping")
    existing = db.get(RolePermission, (role_id, permission_id), populate_existing=True)
    if (existing is not None) == granted:
        return
    members = set(db.scalars(select(UserRole.user_id).where(UserRole.role_id == role_id)))
    versions = lock_rows(
        db, ActorAuthorizationVersion, ActorAuthorizationVersion.actor_id.in_(members)
    )
    if len(versions) != len(members):
        raise ValueError("Incomplete actor versions")
    if granted:
        db.add(RolePermission(role_id=role_id, permission_id=permission_id))
    else:
        db.delete(existing)
    for version in versions:
        version.version += 1
    advance_domains(db, domains)
    db.flush()


def set_category_privacy(db, category_id, *, sensitive: bool, identity_hiding: bool):
    if type(sensitive) is not bool or type(identity_hiding) is not bool:
        raise ValueError("Expected explicit privacy flags")
    domains = lock_domains(db)
    rows = lock_rows(db, Category, Category.id == category_id)
    if not rows:
        raise ValueError("Unknown category")
    row = rows[0]
    if (row.is_sensitive, row.is_identity_hiding) != (sensitive, identity_hiding):
        row.is_sensitive, row.is_identity_hiding = sensitive, identity_hiding
        # The locked category serializes this verification record with the policy update.
        write = db.get(CategoryPolicyWrite, category_id, populate_existing=True)
        if write is None:
            write = CategoryPolicyWrite(category_id=category_id)
            db.add(write)
        write.sensitive, write.identity_hiding = sensitive, identity_hiding
        advance_domains(db, domains)
        db.flush()


def reassign_for_review(db, grievance_id, expected_version, department_id, category_id):
    """Transfer an existing managed record for review; preserve status, owner and confirmation."""
    domains = lock_domains(db)
    rows = lock_rows(db, Grievance, Grievance.id == grievance_id)
    if not rows or rows[0].version != expected_version:
        raise ValueError("Missing or stale grievance")
    row = rows[0]
    drafts = lock_rows(db, GrievanceDraft, GrievanceDraft.id == row.source_draft_id, shared=True)
    if not drafts or drafts[0].state != "confirmed" or drafts[0].owner_id != row.owner_id:
        raise ValueError("Missing confirmed relationship")
    if db.get(Department, department_id) is None:
        raise ValueError("Unknown department")
    categories = lock_rows(db, Category, Category.id == category_id, shared=True)
    if not categories:
        raise ValueError("Unknown category")
    category = categories[0]
    # Reassignment cannot relax an existing restricted or unknown privacy snapshot.
    sensitive = row.sensitive_snapshot if category.is_sensitive is False else True
    hidden = row.identity_hiding_snapshot if category.is_identity_hiding is False else True
    if (
        row.department_id,
        row.category_id,
        row.sensitive_snapshot,
        row.identity_hiding_snapshot,
        row.human_review_required,
    ) == (department_id, category_id, sensitive, hidden, True):
        return
    row.department_id, row.category_id = department_id, category_id
    row.sensitive_snapshot, row.identity_hiding_snapshot = sensitive, hidden
    row.human_review_required = True
    row.version += 1
    advance_domains(db, domains)
    db.flush()
