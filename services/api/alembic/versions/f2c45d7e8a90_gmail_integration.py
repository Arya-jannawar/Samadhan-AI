"""Gmail OAuth connection, thread state, and processed message tracking."""

import sqlalchemy as sa

from alembic import op

revision = "f2c45d7e8a90"
down_revision = "e1b34c6d7f89"


def upgrade():
    op.create_table(
        "gmail_connections",
        sa.Column("mailbox", sa.String(255), primary_key=True),
        sa.Column("access_token", sa.Text(), nullable=False, server_default=""),
        sa.Column("refresh_token", sa.Text(), nullable=False, server_default=""),
        sa.Column("token_expires_at", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(24), nullable=False, server_default="disconnected"),
        sa.Column("history_id", sa.String(64), nullable=True),
        sa.Column("updated_at", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.create_table(
        "gmail_threads",
        sa.Column("thread_id", sa.String(128), primary_key=True),
        sa.Column(
            "owner_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
            index=True,
        ),
        sa.Column("sender_email", sa.String(255), nullable=False, index=True),
        sa.Column("verified_sender", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("preferred_language", sa.String(2), nullable=False, server_default="en"),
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
    op.create_table(
        "gmail_processed_messages",
        sa.Column("message_id", sa.String(128), primary_key=True),
        sa.Column("thread_id", sa.String(128), nullable=False, index=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("processed_at", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("gmail_processed_messages")
    op.drop_table("gmail_threads")
    op.drop_table("gmail_connections")
