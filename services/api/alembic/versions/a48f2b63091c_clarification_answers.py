"""Persist optional clarification responses; downgrade deletes these responses."""

import sqlalchemy as sa

from alembic import op

revision = "a48f2b63091c"
down_revision = "5c23fa81208a"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "clarification_answers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("draft_id", sa.String(36), sa.ForeignKey("grievance_drafts.id"), nullable=False),
        sa.Column("question_type", sa.String(32), nullable=False),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("answer", sa.String(255), nullable=True),
        sa.Column("is_unknown", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("draft_id", "question_type", name="uq_clarification_draft_question"),
        sa.CheckConstraint(
            "question_type IN ('locality', 'taluka', 'onset')", name="ck_clarification_type"
        ),
        sa.CheckConstraint("language IN ('en', 'hi', 'mr')", name="ck_clarification_language"),
        sa.CheckConstraint(
            "(is_unknown = true AND answer IS NULL) OR (is_unknown = false AND answer IS NOT NULL AND length(trim(answer)) > 0)",
            name="ck_clarification_answer",
        ),
    )
    op.create_index("ix_clarification_answers_draft_id", "clarification_answers", ["draft_id"])


def downgrade():
    op.drop_index("ix_clarification_answers_draft_id", table_name="clarification_answers")
    op.drop_table("clarification_answers")
