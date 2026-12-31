"""Persistent WhatsApp notification outbox and citizen opt-in preferences."""

import sqlalchemy as sa

from alembic import op

revision = "e1b34c6d7f89"
down_revision = "d9a23b5c6e78"


def upgrade():
    op.add_column(
        "whatsapp_links",
        sa.Column("opted_in", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "whatsapp_links",
        sa.Column("notifications_paused", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "whatsapp_links",
        sa.Column("last_inbound_at", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.create_table(
        "whatsapp_notifications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("idempotency_key", sa.String(128), unique=True, nullable=False),
        sa.Column(
            "grievance_id",
            sa.String(36),
            sa.ForeignKey("grievances.id", ondelete="CASCADE"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "draft_id",
            sa.String(36),
            sa.ForeignKey("grievance_drafts.id", ondelete="CASCADE"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "recipient_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("notification_type", sa.String(48), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False, server_default="whatsapp"),
        sa.Column("language", sa.String(2), nullable=False, server_default="en"),
        sa.Column("template_name", sa.String(128), nullable=True),
        sa.Column("template_params", sa.JSON(), nullable=False),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column("scheduled_at", sa.BigInteger(), nullable=False, index=True),
        sa.Column("status", sa.String(24), nullable=False, index=True, server_default="pending"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_retry_at", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("provider_message_id", sa.String(128), nullable=True, index=True),
        sa.Column("failure_category", sa.String(64), nullable=True),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("completed_at", sa.BigInteger(), nullable=True),
    )


def downgrade():
    op.drop_table("whatsapp_notifications")
    op.drop_column("whatsapp_links", "last_inbound_at")
    op.drop_column("whatsapp_links", "notifications_paused")
    op.drop_column("whatsapp_links", "opted_in")
