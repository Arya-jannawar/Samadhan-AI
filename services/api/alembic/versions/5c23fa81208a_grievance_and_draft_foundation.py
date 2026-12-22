"""Add grievance intake schema while preserving legacy placeholders.

Downgrade destroys draft/status data and the added grievance columns.
"""

import sqlalchemy as sa

from alembic import op

revision = "5c23fa81208a"
down_revision = "c3f9a42e10d7"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "grievance_drafts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("complaint_text", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=2), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("locality", sa.String(length=255), nullable=True),
        sa.Column("taluka", sa.String(length=255), nullable=True),
        sa.Column("proposed_category_id", sa.String(length=36), nullable=True),
        sa.Column(
            "classification_state",
            sa.String(length=32),
            server_default="unclassified",
            nullable=False,
        ),
        sa.Column(
            "human_review_required", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("state", sa.String(length=32), server_default="captured", nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_by_id", sa.String(length=36), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(state = 'confirmed' AND confirmed_at IS NOT NULL AND confirmed_by_id IS NOT NULL AND confirmed_by_id = owner_id) OR (state <> 'confirmed' AND confirmed_at IS NULL AND confirmed_by_id IS NULL)",
            name="ck_drafts_confirmation",
        ),
        sa.CheckConstraint(
            "classification_state = 'classified' OR human_review_required = true",
            name="ck_drafts_unknown_review",
        ),
        sa.CheckConstraint(
            "classification_state = 'unclassified' OR proposed_category_id IS NOT NULL",
            name="ck_drafts_category",
        ),
        sa.CheckConstraint(
            "classification_state IN ('unclassified', 'proposed', 'classified')",
            name="ck_drafts_classification",
        ),
        sa.CheckConstraint("language IN ('en', 'hi', 'mr')", name="ck_drafts_language"),
        sa.CheckConstraint(
            "state IN ('captured', 'awaiting_clarification', 'awaiting_citizen_confirmation', 'needs_human_review', 'confirmed', 'abandoned')",
            name="ck_drafts_state",
        ),
        sa.CheckConstraint("version >= 1", name="ck_drafts_version"),
        sa.ForeignKeyConstraint(
            ["confirmed_by_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["proposed_category_id"],
            ["categories.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_grievance_drafts_owner_id"), "grievance_drafts", ["owner_id"], unique=False
    )
    op.create_index(
        op.f("ix_grievance_drafts_proposed_category_id"),
        "grievance_drafts",
        ["proposed_category_id"],
        unique=False,
    )
    with op.batch_alter_table("grievances") as batch:
        batch.add_column(sa.Column("source_draft_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("owner_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("category_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("department_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("complaint_text", sa.Text(), nullable=True))
        batch.add_column(sa.Column("language", sa.String(length=2), nullable=True))
        batch.add_column(sa.Column("locality", sa.String(length=255), nullable=True))
        batch.add_column(sa.Column("taluka", sa.String(length=255), nullable=True))
        batch.add_column(sa.Column("sensitive_snapshot", sa.Boolean(), nullable=True))
        batch.add_column(sa.Column("identity_hiding_snapshot", sa.Boolean(), nullable=True))
        batch.add_column(
            sa.Column(
                "human_review_required",
                sa.Boolean(),
                server_default=sa.text("true"),
                nullable=False,
            )
        )
        batch.add_column(sa.Column("version", sa.Integer(), server_default="1", nullable=False))
        batch.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_unique_constraint("uq_grievances_source_draft", ["source_draft_id"])
        batch.create_foreign_key(
            "fk_grievances_draft", "grievance_drafts", ["source_draft_id"], ["id"]
        )
        batch.create_foreign_key("fk_grievances_owner", "users", ["owner_id"], ["id"])
        batch.create_foreign_key("fk_grievances_category", "categories", ["category_id"], ["id"])
        batch.create_foreign_key(
            "fk_grievances_department", "departments", ["department_id"], ["id"]
        )
        batch.create_check_constraint("ck_grievances_version", "version >= 1")
        batch.create_check_constraint(
            "ck_grievances_managed_status",
            "source_draft_id IS NULL OR status IN ('registered', 'awaiting_human_review', 'routed', 'in_progress', 'resolved', 'closed', 'reopened')",
        )
        batch.create_check_constraint(
            "ck_grievances_privacy_review",
            "human_review_required = true OR (sensitive_snapshot IS NOT NULL AND identity_hiding_snapshot IS NOT NULL AND sensitive_snapshot = false AND identity_hiding_snapshot = false)",
        )
        batch.create_check_constraint(
            "ck_grievances_language", "language IS NULL OR language IN ('en', 'hi', 'mr')"
        )
        batch.create_check_constraint(
            "ck_grievances_managed_required",
            "source_draft_id IS NULL OR (owner_id IS NOT NULL AND complaint_text IS NOT NULL AND language IS NOT NULL)",
        )
        batch.create_check_constraint(
            "ck_grievances_unresolved_review",
            "source_draft_id IS NULL OR human_review_required = true OR (category_id IS NOT NULL AND department_id IS NOT NULL)",
        )
    op.create_index("ix_grievances_category_id", "grievances", ["category_id"])
    op.create_index("ix_grievances_department_id", "grievances", ["department_id"])
    op.create_index("ix_grievances_owner_id", "grievances", ["owner_id"])
    op.create_table(
        "grievance_status_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("grievance_id", sa.String(length=36), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=True),
        sa.Column("actor_type", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("correlation_id", sa.String(length=36), nullable=False),
        sa.Column("reason_code", sa.String(length=32), nullable=False),
        sa.CheckConstraint(
            "(actor_type = 'HUMAN' AND actor_id IS NOT NULL) OR (actor_type = 'SYSTEM' AND actor_id IS NULL)",
            name="ck_status_events_actor",
        ),
        sa.CheckConstraint("actor_type IN ('HUMAN', 'SYSTEM')", name="ck_status_events_actor_type"),
        sa.CheckConstraint(
            "new_status IN ('registered', 'awaiting_human_review', 'routed', 'in_progress', 'resolved', 'closed', 'reopened')",
            name="ck_status_events_new",
        ),
        sa.CheckConstraint(
            "previous_status IS NULL OR previous_status IN ('registered', 'awaiting_human_review', 'routed', 'in_progress', 'resolved', 'closed', 'reopened')",
            name="ck_status_events_previous",
        ),
        sa.CheckConstraint(
            "reason_code IN ('registered', 'review_required', 'review_completed', 'routed', 'work_started', 'resolved', 'closed', 'citizen_dispute', 'reopened')",
            name="ck_status_events_reason",
        ),
        sa.CheckConstraint("length(correlation_id) = 36", name="ck_status_events_correlation"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_grievance_status_events_grievance_id"),
        "grievance_status_events",
        ["grievance_id"],
        unique=False,
    )


def downgrade():
    # Destructive: remove event/draft data and all added grievance fields.
    op.drop_index("ix_grievance_status_events_grievance_id", table_name="grievance_status_events")
    op.drop_table("grievance_status_events")
    op.drop_index("ix_grievances_owner_id", table_name="grievances")
    op.drop_index("ix_grievances_department_id", table_name="grievances")
    op.drop_index("ix_grievances_category_id", table_name="grievances")
    with op.batch_alter_table("grievances") as batch:
        for name in (
            "ck_grievances_version",
            "ck_grievances_managed_status",
            "ck_grievances_privacy_review",
            "ck_grievances_language",
            "ck_grievances_managed_required",
            "ck_grievances_unresolved_review",
        ):
            batch.drop_constraint(name, type_="check")
        for name in (
            "fk_grievances_draft",
            "fk_grievances_owner",
            "fk_grievances_category",
            "fk_grievances_department",
        ):
            batch.drop_constraint(name, type_="foreignkey")
        batch.drop_constraint("uq_grievances_source_draft", type_="unique")
        for name in (
            "updated_at",
            "created_at",
            "version",
            "human_review_required",
            "identity_hiding_snapshot",
            "sensitive_snapshot",
            "taluka",
            "locality",
            "language",
            "complaint_text",
            "department_id",
            "category_id",
            "owner_id",
            "source_draft_id",
        ):
            batch.drop_column(name)
    op.drop_index("ix_grievance_drafts_proposed_category_id", table_name="grievance_drafts")
    op.drop_index("ix_grievance_drafts_owner_id", table_name="grievance_drafts")
    op.drop_table("grievance_drafts")
