"""Anonymous submission tracking and identity disclosure logs."""

import sqlalchemy as sa

from alembic import op

revision = "j6a89b1c2d34"
down_revision = "i5f78a0b1c23"


def upgrade():
    op.create_table(
        "anonymous_submissions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "grievance_id",
            sa.String(36),
            sa.ForeignKey("grievances.id", ondelete="CASCADE"),
            unique=True,
            nullable=False,
        ),
        sa.Column("reference", sa.String(64), unique=True, index=True, nullable=False),
        sa.Column("credential_hash", sa.String(128), nullable=False),
        sa.Column("privacy_mode", sa.String(24), nullable=False, server_default="anonymous"),
        sa.Column("redacted_summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "identity_disclosure_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "grievance_id",
            sa.String(36),
            sa.ForeignKey("grievances.id", ondelete="CASCADE"),
            index=True,
            nullable=False,
        ),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), index=True, nullable=False),
        sa.Column("purpose", sa.String(255), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("identity_disclosure_logs")
    op.drop_table("anonymous_submissions")
