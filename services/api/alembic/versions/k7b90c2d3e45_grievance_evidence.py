"""Grievance before/after evidence table with restricted precise coordinates."""

import sqlalchemy as sa

from alembic import op

revision = "k7b90c2d3e45"
down_revision = "j6a89b1c2d34"


def upgrade():
    op.create_table(
        "grievance_evidence",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("grievance_id", sa.String(36), sa.ForeignKey("grievances.id"), nullable=True, index=True),
        sa.Column("draft_id", sa.String(36), sa.ForeignKey("grievance_drafts.id"), nullable=True, index=True),
        sa.Column("side", sa.String(16), nullable=False),
        sa.Column("uploaded_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("media_type", sa.String(32), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("capture_source", sa.String(16), nullable=False, server_default="upload"),
        sa.Column("location_status", sa.String(16), nullable=False, server_default="unavailable"),
        sa.Column("coarse_locality", sa.String(255), nullable=True),
        sa.Column("coarse_latitude", sa.Float(), nullable=True),
        sa.Column("coarse_longitude", sa.Float(), nullable=True),
        sa.Column("precise_latitude", sa.Float(), nullable=True),
        sa.Column("precise_longitude", sa.Float(), nullable=True),
        sa.Column("accuracy_m", sa.Float(), nullable=True),
        sa.Column("audit_id", sa.String(36), sa.ForeignKey("audit_events.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("grievance_evidence")
