"""Retained isolated action and simulated delivery records."""

import sqlalchemy as sa

from alembic import op

revision = "b1ae729cf830"
down_revision = "c91e5a20d4f7"
branch_labels = None
depends_on = None

TABLES = ("action_proposals", "notification_outbox", "mock_delivery_attempts")


def ref(name, target, **kwargs):
    return sa.Column(name, sa.String(36), sa.ForeignKey(target), nullable=False, **kwargs)


def upgrade():
    op.create_table(
        TABLES[0],
        sa.Column("id", sa.String(36), primary_key=True),
        ref("actor_id", "users.id"),
        ref("grievance_id", "grievances.id"),
        ref("department_id", "departments.id"),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("target_id", sa.String(36)),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("correlation_id", sa.String(36), nullable=False),
        sa.Column("audit_id", sa.String(36), sa.ForeignKey("audit_events.id"), unique=True),
        sa.UniqueConstraint("actor_id", "request_id"),
        sa.CheckConstraint("version > 0"),
        sa.CheckConstraint("kind IN ('work_order','start','resolve','route','assign')"),
        sa.CheckConstraint("(kind IN ('route','assign')) = (target_id IS NOT NULL)"),
        sa.CheckConstraint("state IN ('awaiting_approval','rejected','succeeded')"),
        sa.CheckConstraint("(state='awaiting_approval') = (audit_id IS NULL)"),
    )
    op.create_table(
        TABLES[1],
        sa.Column("id", sa.String(36), primary_key=True),
        ref("grievance_id", "grievances.id"),
        ref("recipient_id", "users.id"),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id")),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("correlation_id", sa.String(36), nullable=False),
        sa.Column("created_epoch", sa.BigInteger, nullable=False),
        sa.UniqueConstraint("kind", "source_id"),
        sa.CheckConstraint(
            "kind IN ('registered','routed','assigned','resolution_submitted','resolution_accepted','reopened','escalation_approved')"
        ),
    )
    op.create_table(
        TABLES[2],
        ref("event_id", "notification_outbox.id", primary_key=True),
        sa.Column("attempt", sa.Integer, primary_key=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.CheckConstraint("attempt BETWEEN 1 AND 3"),
        sa.CheckConstraint("status IN ('simulated','failed')"),
    )
    if op.get_bind().dialect.name == "sqlite":
        columns = (
            "id",
            "actor_id",
            "grievance_id",
            "department_id",
            "kind",
            "target_id",
            "version",
            "request_id",
            "correlation_id",
        )
        changed = " OR ".join(f"NEW.{col} IS NOT OLD.{col}" for col in columns)
        op.execute(
            "CREATE TRIGGER finalize_proposal_once BEFORE UPDATE ON action_proposals "
            f"WHEN OLD.state != 'awaiting_approval' OR NEW.state='awaiting_approval' OR {changed} "
            "BEGIN SELECT RAISE(ABORT, 'Retained action proposal'); END"
        )
    for table in TABLES:
        verbs = ("DELETE",) if table == TABLES[0] else ("DELETE", "UPDATE")
        if op.get_bind().dialect.name == "sqlite":
            for verb in verbs:
                op.execute(
                    f"CREATE TRIGGER retain_{table}_{verb} BEFORE {verb} ON {table} BEGIN SELECT RAISE(ABORT,'Retained lab records'); END"
                )
        elif op.get_bind().dialect.name == "postgresql":
            operations = " OR ".join((*verbs, "TRUNCATE"))
            op.execute(
                f"CREATE TRIGGER retain_{table} BEFORE {operations} ON {table} FOR EACH STATEMENT EXECUTE FUNCTION rag_reject_history_mutation()"
            )


def downgrade():
    for table in TABLES:
        if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("Retained lab records prevent downgrade")
    for table in reversed(TABLES):
        op.drop_table(table)
