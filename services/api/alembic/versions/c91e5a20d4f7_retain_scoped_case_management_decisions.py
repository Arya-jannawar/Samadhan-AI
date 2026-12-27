"""retain scoped case management decisions"""

import sqlalchemy as sa

from alembic import op

revision = "c91e5a20d4f7"
down_revision = "24c6a19be803"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "case_decisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("grievance_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=False),
        sa.Column("category_id", sa.String(length=36), nullable=False),
        sa.Column("assignee_id", sa.String(length=36), nullable=True),
        sa.Column("resolution_id", sa.String(length=36), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("audit_id", sa.String(length=36), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint("(action IN ('accept','dispute')) = (resolution_id IS NOT NULL)"),
        sa.CheckConstraint("(action='assign') = (assignee_id IS NOT NULL)"),
        sa.CheckConstraint("action IN ('route','transfer','assign','start','resolve','accept','dispute')"),
        sa.CheckConstraint("version > 1"),
        sa.ForeignKeyConstraint(
            ["assignee_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audit_events.id"],
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
        ),
        sa.ForeignKeyConstraint(
            ["resolution_id"],
            ["case_decisions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("audit_id"),
        sa.UniqueConstraint("grievance_id", "version"),
    )
    op.create_index(
        op.f("ix_case_decisions_grievance_id"), "case_decisions", ["grievance_id"], unique=False
    )
    op.create_table(
        "case_review_mandates",
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("grievance_id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=False),
        sa.Column("permission", sa.String(length=48), nullable=False),
        sa.CheckConstraint(
            "permission IN ('case.review_initial','case.handle_sensitive','case.handle_identity_hidden')"
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
        ),
        sa.PrimaryKeyConstraint("actor_id", "grievance_id", "department_id", "permission"),
    )
    if op.get_bind().dialect.name == "sqlite":
        for verb in ("UPDATE", "DELETE"):
            op.execute(
                f"CREATE TRIGGER retain_case_{verb} BEFORE {verb} ON case_decisions BEGIN SELECT RAISE(ABORT, 'Retained case decision'); END"
            )
    elif op.get_bind().dialect.name == "postgresql":
        op.execute(
            "CREATE TRIGGER retain_case_decisions BEFORE UPDATE OR DELETE OR TRUNCATE ON case_decisions FOR EACH STATEMENT EXECUTE FUNCTION rag_reject_history_mutation()"
        )


def downgrade():
    for table in ("case_decisions", "case_review_mandates"):
        if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("Retained case management records prevent downgrade")
    op.drop_table("case_review_mandates")
    op.drop_index(op.f("ix_case_decisions_grievance_id"), table_name="case_decisions")
    op.drop_table("case_decisions")
