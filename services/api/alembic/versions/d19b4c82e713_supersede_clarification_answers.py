"""Retain superseded clarification answers and constrain the active answer."""

import sqlalchemy as sa

from alembic import op

revision = "d19b4c82e713"
down_revision = "a48f2b63091c"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("clarification_answers") as batch:
        batch.drop_constraint("uq_clarification_draft_question", type_="unique")
        batch.add_column(sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "uq_clarification_active_draft_question",
        "clarification_answers",
        ["draft_id", "question_type"],
        unique=True,
        sqlite_where=sa.text("superseded_at IS NULL"),
        postgresql_where=sa.text("superseded_at IS NULL"),
    )


def downgrade():
    # The old schema cannot retain supersession or multiple historical answers.
    superseded = (
        op.get_bind()
        .execute(
            sa.text("SELECT 1 FROM clarification_answers WHERE superseded_at IS NOT NULL LIMIT 1")
        )
        .first()
    )
    duplicate = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT 1 FROM clarification_answers GROUP BY draft_id, question_type HAVING COUNT(*) > 1 LIMIT 1"
            )
        )
        .first()
    )
    if superseded is not None or duplicate is not None:
        raise RuntimeError(
            "Downgrade blocked: historical clarification answers require preservation"
        )
    op.drop_index("uq_clarification_active_draft_question", table_name="clarification_answers")
    with op.batch_alter_table("clarification_answers") as batch:
        batch.drop_column("superseded_at")
        batch.create_unique_constraint(
            "uq_clarification_draft_question", ["draft_id", "question_type"]
        )
