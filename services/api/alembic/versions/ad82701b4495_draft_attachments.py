"""Retained, private supporting file for a citizen draft."""

import sqlalchemy as sa

from alembic import op

revision = "ad82701b4495"
down_revision = "c1f47a8d2390"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "draft_attachments",
        sa.Column("draft_id", sa.String(36), sa.ForeignKey("grievance_drafts.id"), primary_key=True),
        sa.Column("media_type", sa.String(32), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM draft_attachments")):
        raise RuntimeError("Retained supporting files prevent downgrade")
    op.drop_table("draft_attachments")
