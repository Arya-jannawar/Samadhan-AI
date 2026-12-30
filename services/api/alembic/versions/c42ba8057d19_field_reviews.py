"""Retain field photo observations and audit references."""

import sqlalchemy as sa

from alembic import op

revision = "c42ba8057d19"
down_revision = "f12c7d080214"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "field_reviews",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("grievance_id", sa.String(36), sa.ForeignKey("grievances.id"), nullable=False),
        sa.Column("case_version", sa.Integer, nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("audit_id", sa.String(36), sa.ForeignKey("audit_events.id"), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("before_photo", sa.LargeBinary(), nullable=False),
        sa.Column("after_photo", sa.LargeBinary(), nullable=False),
        sa.Column("observations", sa.JSON(), nullable=False),
        sa.UniqueConstraint("grievance_id", "request_id"),
    )
    op.create_index("ix_field_reviews_grievance_id", "field_reviews", ["grievance_id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM field_reviews")):
        raise RuntimeError("Retained field reviews prevent downgrade")
    op.drop_table("field_reviews")
