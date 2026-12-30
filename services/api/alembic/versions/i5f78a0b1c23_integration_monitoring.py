"""Integration health records and deduplicated administrator alerts."""

import sqlalchemy as sa

from alembic import op

revision = "i5f78a0b1c23"
down_revision = "h4e67f9a0b12"


def upgrade():
    op.create_table(
        "integration_health_records",
        sa.Column("integration", sa.String(48), primary_key=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("configured", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("last_success_at", sa.BigInteger(), nullable=True),
        sa.Column("last_failure_at", sa.BigInteger(), nullable=True),
        sa.Column("error_category", sa.String(64), nullable=True),
        sa.Column("recovery_status", sa.String(32), nullable=False, server_default="none"),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.create_table(
        "integration_alerts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("dedup_key", sa.String(128), unique=True, nullable=False),
        sa.Column("integration", sa.String(48), nullable=False, index=True),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("message", sa.String(255), nullable=False),
        sa.Column("resolved_at", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("integration_alerts")
    op.drop_table("integration_health_records")
