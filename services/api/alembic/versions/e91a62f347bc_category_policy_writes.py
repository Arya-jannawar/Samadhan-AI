"""Retain the latest coordinated policy write without inferring legacy changes."""

import sqlalchemy as sa

from alembic import op

revision = "e91a62f347bc"
down_revision = "b3c742a8d190"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "category_policy_writes",
        sa.Column("category_id", sa.String(36), sa.ForeignKey("categories.id"), primary_key=True),
        sa.Column("sensitive", sa.Boolean(create_constraint=True), nullable=False),
        sa.Column("identity_hiding", sa.Boolean(create_constraint=True), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM category_policy_writes LIMIT 1")):
        raise RuntimeError("Retained category policy writes prevent downgrade")
    op.drop_table("category_policy_writes")
