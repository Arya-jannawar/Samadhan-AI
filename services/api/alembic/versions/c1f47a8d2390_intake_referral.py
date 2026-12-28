"""Optional citizen-authorized catalog referral for sealed intake."""

import sqlalchemy as sa

from alembic import op

revision = "c1f47a8d2390"
down_revision = "b1ae729cf830"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "intake_referrals",
        sa.Column("grievance_id", sa.String(36), sa.ForeignKey("grievances.id"), primary_key=True),
        sa.Column("category_id", sa.String(36), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id"), nullable=False),
        sa.Column(
            "audit_id", sa.String(36), sa.ForeignKey("audit_events.id"), nullable=False, unique=True
        ),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM intake_referrals")):
        raise RuntimeError("Retained lab referral records prevent downgrade")
    op.drop_table("intake_referrals")
