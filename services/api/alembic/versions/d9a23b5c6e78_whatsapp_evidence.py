"""Persistent WhatsApp image and GPS location evidence."""

import sqlalchemy as sa

from alembic import op

revision = "d9a23b5c6e78"
down_revision = "c8f12a4b5d67"


def upgrade():
    op.create_table(
        "whatsapp_evidence",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "draft_id",
            sa.String(36),
            sa.ForeignKey("grievance_drafts.id", ondelete="CASCADE"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "owner_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("evidence_type", sa.String(16), nullable=False),
        sa.Column("provider_message_id", sa.String(128), nullable=False, index=True),
        sa.Column("sha256", sa.String(64), nullable=True, index=True),
        sa.Column("media_type", sa.String(64), nullable=True),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.Column("ai_observation", sa.Text(), nullable=True),
        sa.Column("ai_category", sa.String(128), nullable=True),
        sa.Column("ai_confidence", sa.Float(), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("location_name", sa.String(255), nullable=True),
        sa.Column("address", sa.String(512), nullable=True),
        sa.Column(
            "verification_status",
            sa.String(32),
            nullable=False,
            server_default="unverified",
        ),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("whatsapp_evidence")
