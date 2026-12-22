"""Seed explicit role permissions; no user assignments are created."""

import sqlalchemy as sa

from alembic import op

revision = "b7e4a19c5d20"
down_revision = "60bab2a3c2bb"
branch_labels = None
depends_on = None

ROLES = {
    "citizen": "00000000-0000-4000-8000-000000000001",
    "officer": "00000000-0000-4000-8000-000000000002",
    "department_admin": "00000000-0000-4000-8000-000000000003",
    "system_admin": "00000000-0000-4000-8000-000000000004",
}
PERMISSIONS = {
    "grievance.create_own": "00000000-0000-4000-9000-000000000001",
    "grievance.read_own": "00000000-0000-4000-9000-000000000002",
    "grievance.read_department": "00000000-0000-4000-9000-000000000003",
    "grievance.update_department": "00000000-0000-4000-9000-000000000004",
    "department.manage_assignments": "00000000-0000-4000-9000-000000000005",
    "system.manage_configuration": "00000000-0000-4000-9000-000000000006",
    "audit.read": "00000000-0000-4000-9000-000000000007",
}
POLICY = {
    "citizen": ("grievance.create_own", "grievance.read_own"),
    "officer": ("grievance.read_department", "grievance.update_department"),
    "department_admin": (
        "grievance.read_department",
        "grievance.update_department",
        "department.manage_assignments",
    ),
    "system_admin": ("system.manage_configuration", "audit.read"),
}


def upgrade():
    connection = op.get_bind()
    if op.get_context().as_sql:
        raise RuntimeError("Permission migration requires an online connection for validation")
    for code, identifier in ROLES.items():
        found = connection.execute(
            sa.text("SELECT code FROM roles WHERE id = :id"), {"id": identifier}
        ).scalar_one_or_none()
        if found != code:
            raise RuntimeError("Required role definition is missing or inconsistent")
    for code, identifier in PERMISSIONS.items():
        found = connection.execute(
            sa.text("SELECT code FROM permissions WHERE id = :id"), {"id": identifier}
        ).scalar_one_or_none()
        if found != code:
            raise RuntimeError("Required permission definition is missing or inconsistent")
    pairs = [
        {"role_id": ROLES[role], "permission_id": PERMISSIONS[permission]}
        for role, permissions in POLICY.items()
        for permission in permissions
    ]
    for pair in pairs:
        exists = connection.execute(
            sa.text(
                "SELECT 1 FROM role_permissions WHERE role_id = :role_id AND permission_id = :permission_id"
            ),
            pair,
        ).first()
        if exists:
            raise RuntimeError("Expected policy mapping already exists; manual review required")
    connection.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) VALUES (:role_id, :permission_id)"
        ),
        pairs,
    )


def downgrade():
    connection = op.get_bind()
    if op.get_context().as_sql:
        raise RuntimeError("Permission migration requires an online connection")
    pairs = [
        {"role_id": ROLES[role], "permission_id": PERMISSIONS[permission]}
        for role, permissions in POLICY.items()
        for permission in permissions
    ]
    connection.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE role_id = :role_id AND permission_id = :permission_id"
        ),
        pairs,
    )
