"""duplicate review pairs"""

import sqlalchemy as sa

from alembic import op

revision = "174bb971a05d"
down_revision = "0d74c4a21f88"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "duplicate_review_mandates",
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
        ),
        sa.PrimaryKeyConstraint("actor_id", "department_id"),
    )
    op.create_table(
        "duplicate_pairs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=False),
        sa.Column("first_id", sa.String(length=36), nullable=False),
        sa.Column("second_id", sa.String(length=36), nullable=False),
        sa.Column("first_version", sa.Integer(), nullable=False),
        sa.Column("second_version", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("assessment", sa.JSON(), nullable=False),
        sa.CheckConstraint("state IN ('pending','accepted','rejected','withdrawn')"),
        sa.CheckConstraint("first_id < second_id"),
        sa.CheckConstraint("version >= 1 AND first_version >= 1 AND second_version >= 1"),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["first_id"],
            ["grievances.id"],
        ),
        sa.ForeignKeyConstraint(
            ["second_id"],
            ["grievances.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("first_id", "second_id"),
    )
    op.create_index(
        op.f("ix_duplicate_pairs_first_id"), "duplicate_pairs", ["first_id"], unique=False
    )
    op.create_index(
        op.f("ix_duplicate_pairs_second_id"), "duplicate_pairs", ["second_id"], unique=False
    )
    op.create_table(
        "duplicate_decisions",
        sa.Column("audit_id", sa.String(length=36), nullable=False),
        sa.Column("pair_id", sa.String(length=36), nullable=False),
        sa.Column("pair_version", sa.Integer(), nullable=False),
        sa.Column("first_version", sa.Integer(), nullable=False),
        sa.Column("second_version", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.CheckConstraint("decision IN ('accepted','rejected','withdrawn')"),
        sa.CheckConstraint("pair_version >= 2"),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audit_events.id"],
        ),
        sa.ForeignKeyConstraint(
            ["pair_id"],
            ["duplicate_pairs.id"],
        ),
        sa.PrimaryKeyConstraint("audit_id"),
        sa.UniqueConstraint("pair_id", "pair_version"),
    )
    op.create_table(
        "duplicate_groups",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("roster_key", sa.String(64), nullable=False, unique=True),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id"), nullable=False),
        sa.Column(
            "audit_id", sa.String(36), sa.ForeignKey("audit_events.id"), nullable=False, unique=True
        ),
    )
    op.create_table(
        "duplicate_group_members",
        sa.Column(
            "group_id", sa.String(36), sa.ForeignKey("duplicate_groups.id"), primary_key=True
        ),
        sa.Column("grievance_id", sa.String(36), sa.ForeignKey("grievances.id"), primary_key=True),
        sa.Column("grievance_version", sa.Integer(), nullable=False),
        sa.CheckConstraint("grievance_version >= 1"),
    )
    op.create_table(
        "duplicate_group_withdrawals",
        sa.Column(
            "group_id", sa.String(36), sa.ForeignKey("duplicate_groups.id"), primary_key=True
        ),
        sa.Column(
            "audit_id", sa.String(36), sa.ForeignKey("audit_events.id"), unique=True, nullable=False
        ),
    )
    for table in (
        "duplicate_decisions",
        "duplicate_groups",
        "duplicate_group_members",
        "duplicate_group_withdrawals",
    ):
        if op.get_bind().dialect.name == "sqlite":
            for action in ("UPDATE", "DELETE"):
                op.execute(
                    f"CREATE TRIGGER retain_{table}_{action} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT, 'Retained duplicate review'); END"
                )
        elif op.get_bind().dialect.name == "postgresql":
            op.execute(
                f"CREATE TRIGGER retain_{table} BEFORE UPDATE OR DELETE OR TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION rag_reject_history_mutation()"
            )


def downgrade():
    for table in (
        "duplicate_group_withdrawals",
        "duplicate_group_members",
        "duplicate_groups",
        "duplicate_decisions",
        "duplicate_pairs",
        "duplicate_review_mandates",
    ):
        if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("Retained duplicate review authority prevents downgrade")
    op.drop_table("duplicate_group_withdrawals")
    op.drop_table("duplicate_group_members")
    op.drop_table("duplicate_groups")
    op.drop_table("duplicate_decisions")
    op.drop_index(op.f("ix_duplicate_pairs_second_id"), table_name="duplicate_pairs")
    op.drop_index(op.f("ix_duplicate_pairs_first_id"), table_name="duplicate_pairs")
    op.drop_table("duplicate_pairs")
    op.drop_table("duplicate_review_mandates")
