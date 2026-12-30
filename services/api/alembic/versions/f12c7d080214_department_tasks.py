"""Add department tasks and retain their decision history."""

import sqlalchemy as sa

from alembic import op

revision = "f12c7d080214"
down_revision = "ad82701b4495"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "department_tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("grievance_id", sa.String(36), sa.ForeignKey("grievances.id"), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id"), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("dependencies", sa.JSON, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.CheckConstraint("status IN ('pending','active','completed','intervention')"),
        sa.CheckConstraint("version > 0"),
    )
    for column in ("grievance_id", "department_id"):
        op.create_index(f"ix_department_tasks_{column}", "department_tasks", [column])
    op.create_table(
        "department_task_events",
        sa.Column("audit_id", sa.String(36), sa.ForeignKey("audit_events.id"), primary_key=True),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("department_tasks.id"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id"), nullable=False),
        sa.Column("requested_department_id", sa.String(36), sa.ForeignKey("departments.id")),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.UniqueConstraint("task_id", "version"),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM department_tasks")):
        raise RuntimeError("Retained department tasks prevent downgrade")
    op.drop_table("department_task_events")
    op.drop_table("department_tasks")
