"""WhatsApp delivery status tracking and retry metadata."""

import sqlalchemy as sa

from alembic import op

revision = "b7e91f2a3c45"
down_revision = "ea7b900c3162"


def upgrade():
    op.add_column(
        "whatsapp_receipts",
        sa.Column("status", sa.String(32), nullable=False, server_default="received"),
    )
    op.add_column(
        "whatsapp_receipts",
        sa.Column("provider_message_id", sa.String(128), nullable=True),
    )
    op.add_column(
        "whatsapp_receipts",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "whatsapp_receipts",
        sa.Column("next_retry_at", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "whatsapp_receipts",
        sa.Column("status_updated_at", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "whatsapp_receipts",
        sa.Column("last_error", sa.String(256), nullable=True),
    )
    op.create_index(
        "ix_whatsapp_receipts_provider_message_id",
        "whatsapp_receipts",
        ["provider_message_id"],
    )


def downgrade():
    op.drop_index("ix_whatsapp_receipts_provider_message_id", table_name="whatsapp_receipts")
    op.drop_column("whatsapp_receipts", "last_error")
    op.drop_column("whatsapp_receipts", "status_updated_at")
    op.drop_column("whatsapp_receipts", "next_retry_at")
    op.drop_column("whatsapp_receipts", "attempts")
    op.drop_column("whatsapp_receipts", "provider_message_id")
    op.drop_column("whatsapp_receipts", "status")
