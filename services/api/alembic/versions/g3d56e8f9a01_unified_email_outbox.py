"""Unified email outbox columns and citizen communication preferences."""

import sqlalchemy as sa

from alembic import op

revision = "g3d56e8f9a01"
down_revision = "f2c45d7e8a90"


def upgrade():
    op.add_column(
        "whatsapp_notifications",
        sa.Column("thread_id", sa.String(128), nullable=True, index=True),
    )
    op.add_column(
        "whatsapp_notifications",
        sa.Column("subject", sa.String(255), nullable=True),
    )
    op.add_column(
        "whatsapp_notifications",
        sa.Column("html_body", sa.Text(), nullable=True),
    )
    op.create_table(
        "communication_preferences",
        sa.Column(
            "user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("email_opted_in", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("whatsapp_opted_in", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("preferred_channel", sa.String(16), nullable=False, server_default="both"),
        sa.Column("preferred_language", sa.String(2), nullable=False, server_default="en"),
        sa.Column(
            "reminder_cooldown_seconds", sa.Integer(), nullable=False, server_default="21600"
        ),
        sa.Column("updated_at", sa.BigInteger(), nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_table("communication_preferences")
    op.drop_column("whatsapp_notifications", "html_body")
    op.drop_column("whatsapp_notifications", "subject")
    op.drop_index("ix_whatsapp_notifications_thread_id", table_name="whatsapp_notifications")
    op.drop_column("whatsapp_notifications", "thread_id")
