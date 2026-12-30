"""WhatsApp pairing and webhook delivery receipts."""

import sqlalchemy as sa

from alembic import op

revision = "ea7b900c3162"
down_revision = "c42ba8057d19"


def upgrade():
    op.create_table(
        "whatsapp_links",
        sa.Column(
            "owner_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("challenge", sa.String(64), unique=True),
        sa.Column("sender", sa.String(64), unique=True),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("expires", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "whatsapp_receipts",
        sa.Column("message_key", sa.String(64), primary_key=True),
        sa.Column("reply", sa.String(1024)),
        sa.Column("lease_until", sa.BigInteger(), nullable=False),
        sa.Column("created", sa.BigInteger(), nullable=False, index=True),
    )


def downgrade():
    op.drop_table("whatsapp_receipts")
    op.drop_table("whatsapp_links")
