"""Persistent WhatsApp multilingual conversation state."""

import sqlalchemy as sa

from alembic import op

revision = "c8f12a4b5d67"
down_revision = "b7e91f2a3c45"


def upgrade():
    op.create_table(
        "whatsapp_conversations",
        sa.Column(
            "owner_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("preferred_language", sa.String(2), nullable=False, server_default="en"),
        sa.Column("reply_style", sa.String(20), nullable=False, server_default="en"),
        sa.Column("current_intent", sa.String(32), nullable=False, server_default="idle"),
        sa.Column(
            "active_draft_id",
            sa.String(36),
            sa.ForeignKey("grievance_drafts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("supplied_fields", sa.JSON(), nullable=False),
        sa.Column("missing_fields", sa.JSON(), nullable=False),
        sa.Column(
            "pending_confirmation",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("authorized_reference", sa.String(64), nullable=True),
        sa.Column("updated_at", sa.BigInteger(), nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_table("whatsapp_conversations")
