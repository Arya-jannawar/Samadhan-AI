"""Add optional audit metadata while preserving legacy rows."""

import sqlalchemy as sa

from alembic import op

revision = "c3f9a42e10d7"
down_revision = "b7e4a19c5d20"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("audit_events", sa.Column("actor_type", sa.String(32), nullable=True))
    op.add_column("audit_events", sa.Column("model_id", sa.String(128), nullable=True))
    op.add_column("audit_events", sa.Column("confidence", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("audit_events", "confidence")
    op.drop_column("audit_events", "model_id")
    op.drop_column("audit_events", "actor_type")
