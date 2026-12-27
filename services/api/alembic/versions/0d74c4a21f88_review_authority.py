"""Scoped reviewer mandates and append-only provenance. No grants or legacy backfill."""

import sqlalchemy as sa

from alembic import op

revision = "0d74c4a21f88"
down_revision = "e91a62f347bc"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "rag_review_mandates",
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column(
            "department_id", sa.String(36), sa.ForeignKey("departments.id"), primary_key=True
        ),
        sa.Column("dataset", sa.String(32), primary_key=True),
        sa.Column("operation", sa.String(16), primary_key=True),
        sa.CheckConstraint("operation IN ('approve','attest','revoke','withdraw')"),
        sa.CheckConstraint("dataset IN ('official_historical','fictional_fixture')"),
    )
    op.create_table(
        "rag_review_sources",
        sa.Column(
            "historical_id",
            sa.String(36),
            sa.ForeignKey("historical_grievances.id"),
            primary_key=True,
        ),
        sa.Column("dataset", sa.String(32), nullable=False),
        sa.Column(
            "import_id", sa.String(36), sa.ForeignKey("dataset_import_runs.id"), nullable=False
        ),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id"), nullable=False),
        sa.Column("category_id", sa.String(36), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.CheckConstraint("dataset IN ('official_historical','fictional_fixture')"),
    )
    op.create_table(
        "rag_review_decisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column(
            "domain_id", sa.String(36), sa.ForeignKey("rag_release_domains.id"), nullable=False
        ),
        sa.Column(
            "historical_id",
            sa.String(36),
            sa.ForeignKey("rag_review_sources.historical_id"),
            nullable=False,
        ),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id"), nullable=False),
        sa.Column("category_id", sa.String(36), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column(
            "document_revision",
            sa.String(36),
            sa.ForeignKey("rag_historical_approvals.id"),
            nullable=False,
        ),
        sa.Column("attestation_id", sa.String(36), sa.ForeignKey("rag_resolution_attestations.id")),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("import_checksum", sa.String(64), nullable=False),
        sa.Column("dataset_version", sa.String(128), nullable=False),
        sa.Column("policy_version", sa.String(128), nullable=False),
        sa.Column("reason", sa.String(40), nullable=False),
        sa.Column("corroboration_digest", sa.String(64)),
        sa.CheckConstraint(
            "(operation = 'attest' AND corroboration_digest IS NOT NULL AND length(corroboration_digest) = 64) OR (operation <> 'attest' AND corroboration_digest IS NULL)"
        ),
        sa.Column("correlation_id", sa.String(36), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "(operation IN ('approve','revoke') AND attestation_id IS NULL) OR (operation IN ('attest','withdraw') AND attestation_id IS NOT NULL)"
        ),
    )
    postgres = op.get_bind().dialect.name == "postgresql"
    if postgres:
        op.execute("""CREATE FUNCTION rag_reject_history_mutation() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN RAISE EXCEPTION 'Retained review history'; END; $$""")
    for table in ("rag_review_sources", "rag_review_decisions"):
        if postgres:
            op.execute(
                f"CREATE TRIGGER guard_{table} BEFORE UPDATE OR DELETE OR TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION rag_reject_history_mutation()"
            )
        else:
            for action in ("UPDATE", "DELETE"):
                op.execute(
                    f"CREATE TRIGGER guard_{table}_{action} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT, 'Retained review history'); END"
                )


def downgrade():
    for table in ("rag_review_decisions", "rag_review_sources", "rag_review_mandates"):
        if op.get_bind().scalar(sa.text(f"SELECT 1 FROM {table} LIMIT 1")):
            raise RuntimeError("Retained reviewer authority prevents downgrade")
    for table in ("rag_review_decisions", "rag_review_sources", "rag_review_mandates"):
        op.drop_table(table)
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION rag_reject_history_mutation()")
