"""individual sla intelligence"""

import sqlalchemy as sa

from alembic import op

revision = "24c6a19be803"
down_revision = "174bb971a05d"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sla_mandates",
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=False),
        sa.Column("operation", sa.String(length=12), nullable=False),
        sa.CheckConstraint("operation IN ('review','adjust')"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
        ),
        sa.PrimaryKeyConstraint("actor_id", "department_id", "operation"),
    )
    op.create_table(
        "sla_assessments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("grievance_id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("audit_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audit_events.id"],
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("audit_id"),
    )
    op.create_index(
        op.f("ix_sla_assessments_grievance_id"), "sla_assessments", ["grievance_id"], unique=False
    )
    op.create_table(
        "sla_clocks",
        sa.Column("grievance_id", sa.String(length=36), nullable=False),
        sa.Column("policy", sa.JSON(), nullable=False),
        sa.Column("registration", sa.DateTime(timezone=True), nullable=False),
        sa.Column("original_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("original_deadline > registration"),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
        ),
        sa.PrimaryKeyConstraint("grievance_id"),
    )
    op.create_table(
        "sla_adjustments",
        sa.Column("grievance_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("policy_basis", sa.String(length=64), nullable=False),
        sa.Column("audit_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint("version > 0"),
        sa.ForeignKeyConstraint(
            ["audit_id"],
            ["audit_events.id"],
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["sla_clocks.grievance_id"],
        ),
        sa.PrimaryKeyConstraint("grievance_id", "version"),
        sa.UniqueConstraint("audit_id"),
    )
    op.create_table(
        "sla_alerts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("grievance_id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("active_slot", sa.Integer(), nullable=True),
        sa.Column("assessment_id", sa.String(length=36), nullable=False),
        sa.CheckConstraint(
            "kind IN ('approaching_deadline','elevated_risk','actual_breach','policy_unavailable','escalation_review')"
        ),
        sa.CheckConstraint("active_slot IS NULL OR active_slot=1"),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["sla_assessments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("grievance_id", "kind", "active_slot"),
    )
    op.create_index(
        op.f("ix_sla_alerts_grievance_id"), "sla_alerts", ["grievance_id"], unique=False
    )
    op.create_table(
        "sla_proposals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("grievance_id", sa.String(length=36), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=False),
        sa.Column("basis", sa.String(length=64), nullable=False),
        sa.Column("assessment_id", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.String(length=24), nullable=False),
        sa.Column("state", sa.String(length=12), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("decision_audit_id", sa.String(length=36), nullable=True),
        sa.CheckConstraint(
            "(state='pending' AND version=1 AND decision_audit_id IS NULL) OR (state IN ('accepted','rejected') AND version=2 AND decision_audit_id IS NOT NULL)"
        ),
        sa.CheckConstraint("reason IN ('actual_breach','elevated_risk')"),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["sla_assessments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["decision_audit_id"],
            ["audit_events.id"],
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("decision_audit_id"),
        sa.UniqueConstraint("grievance_id", "basis"),
    )
    op.create_index(
        op.f("ix_sla_proposals_grievance_id"), "sla_proposals", ["grievance_id"], unique=False
    )

    for table in ("sla_clocks", "sla_adjustments", "sla_assessments"):
        if op.get_bind().dialect.name == "sqlite":
            for action in ("UPDATE", "DELETE"):
                op.execute(
                    f"CREATE TRIGGER retain_{table}_{action} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT, 'Retained SLA record'); END"
                )
        elif op.get_bind().dialect.name == "postgresql":
            op.execute(
                f"CREATE TRIGGER retain_{table} BEFORE UPDATE OR DELETE OR TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION rag_reject_history_mutation()"
            )

    # A pending proposal may receive exactly one disposition. Its evidence binding is permanent.
    fixed = ("id", "grievance_id", "department_id", "basis", "assessment_id", "reason")
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        changed = " OR ".join(f"NEW.{column} IS NOT OLD.{column}" for column in fixed)
        op.execute(f"""CREATE TRIGGER retain_sla_proposal_update BEFORE UPDATE ON sla_proposals
            WHEN OLD.state != 'pending' OR NEW.state = 'pending' OR {changed}
            BEGIN SELECT RAISE(ABORT, 'Retained SLA proposal'); END""")
        op.execute("""CREATE TRIGGER retain_sla_proposal_delete BEFORE DELETE ON sla_proposals
            BEGIN SELECT RAISE(ABORT, 'Retained SLA proposal'); END""")
    elif dialect == "postgresql":
        changed = " OR ".join(f"NEW.{column} IS DISTINCT FROM OLD.{column}" for column in fixed)
        op.execute(f"""CREATE FUNCTION sla_check_disposition() RETURNS trigger LANGUAGE plpgsql
            SET search_path = pg_catalog AS $$ BEGIN
            IF OLD.state <> 'pending' OR NEW.state = 'pending' OR {changed} THEN
                RAISE EXCEPTION 'Retained SLA proposal';
            END IF;
            RETURN NEW;
            END; $$""")
        op.execute("""CREATE TRIGGER retain_sla_proposal_update BEFORE UPDATE ON sla_proposals
            FOR EACH ROW EXECUTE FUNCTION sla_check_disposition()""")
        op.execute("""CREATE TRIGGER retain_sla_proposal_delete BEFORE DELETE OR TRUNCATE ON sla_proposals
            FOR EACH STATEMENT EXECUTE FUNCTION rag_reject_history_mutation()""")


def downgrade():
    for table in (
        "sla_mandates",
        "sla_clocks",
        "sla_adjustments",
        "sla_assessments",
        "sla_alerts",
        "sla_proposals",
    ):
        if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("Retained SLA records prevent downgrade")
    op.drop_index(op.f("ix_sla_proposals_grievance_id"), table_name="sla_proposals")
    op.drop_table("sla_proposals")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION sla_check_disposition()")
    op.drop_index(op.f("ix_sla_alerts_grievance_id"), table_name="sla_alerts")
    op.drop_table("sla_alerts")
    op.drop_table("sla_adjustments")
    op.drop_table("sla_clocks")
    op.drop_index(op.f("ix_sla_assessments_grievance_id"), table_name="sla_assessments")
    op.drop_table("sla_assessments")
    op.drop_table("sla_mandates")
