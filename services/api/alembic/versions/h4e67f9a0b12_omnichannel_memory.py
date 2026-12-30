"""Unified omnichannel conversation memory table."""

import sqlalchemy as sa

from alembic import op

revision = "h4e67f9a0b12"
down_revision = "g3d56e8f9a01"


def upgrade():
    op.create_table(
        "omnichannel_memories",
        sa.Column(
            "owner_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("preferred_language", sa.String(2), nullable=False, server_default="en"),
        sa.Column(
            "active_draft_id",
            sa.String(36),
            sa.ForeignKey("grievance_drafts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("expected_draft_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_intent", sa.String(32), nullable=False, server_default="idle"),
        sa.Column("supplied_fields", sa.JSON(), nullable=False),
        sa.Column("missing_fields", sa.JSON(), nullable=False),
        sa.Column(
            "pending_confirmation",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("last_channel", sa.String(16), nullable=False, server_default="web"),
        sa.Column("last_grievance_ref", sa.String(64), nullable=True),
        sa.Column("recent_turns", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_table("omnichannel_memories")
