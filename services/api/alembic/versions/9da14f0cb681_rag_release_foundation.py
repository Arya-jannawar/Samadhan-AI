"""Disabled RAG release foundations; retain existing audit history."""

import sqlalchemy as sa

from alembic import op

revision = "9da14f0cb681"
down_revision = "d19b4c82e713"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "rag_release_domains",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("dataset", sa.String(32), nullable=False),
        sa.Column("epoch", sa.BigInteger, nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.UniqueConstraint("dataset"),
        sa.CheckConstraint("dataset IN ('official_historical','fictional_fixture')"),
        sa.CheckConstraint("epoch > 0"),
        sa.CheckConstraint("status IN ('disabled','enabled')"),
    )
    op.create_table(
        "actor_authorization_versions",
        sa.Column(
            "actor_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("version", sa.BigInteger, nullable=False),
        sa.CheckConstraint("version > 0"),
    )
    op.create_table(
        "rag_generations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "domain_id", sa.String(36), sa.ForeignKey("rag_release_domains.id"), nullable=False
        ),
        sa.Column("dataset_version", sa.String(128), nullable=False),
        sa.Column("policy_version", sa.String(128), nullable=False),
        sa.Column("model_id", sa.String(128), nullable=False),
        sa.Column("index_version", sa.String(128), nullable=False),
        sa.Column("contract_version", sa.String(128), nullable=False),
        sa.Column("dimensions", sa.Integer, nullable=False),
        sa.Column("row_count", sa.Integer, nullable=False),
        sa.Column("model_revision", sa.String(128), nullable=False),
        sa.Column("active_slot", sa.Integer, nullable=True),
        sa.UniqueConstraint("domain_id", "id"),
        sa.UniqueConstraint("domain_id", "active_slot"),
        sa.CheckConstraint("active_slot IS NULL OR active_slot = 1"),
        sa.CheckConstraint("row_count BETWEEN 0 AND 10000 AND dimensions BETWEEN 1 AND 8192"),
    )
    op.create_table(
        "rag_query_projections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "domain_id", sa.String(36), sa.ForeignKey("rag_release_domains.id"), nullable=False
        ),
        sa.Column("grievance_id", sa.String(36), sa.ForeignKey("grievances.id"), nullable=False),
        sa.Column("grievance_version", sa.BigInteger, nullable=False),
        sa.Column("policy_version", sa.String(128), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("active_slot", sa.Integer, nullable=True),
        sa.UniqueConstraint("domain_id", "grievance_id", "active_slot"),
        sa.CheckConstraint(
            "((status = 'approved' AND active_slot IS NOT NULL AND active_slot = 1) OR (status = 'revoked' AND active_slot IS NULL))"
        ),
        sa.CheckConstraint("length(digest) = 64"),
        sa.CheckConstraint("grievance_version > 0"),
        sa.UniqueConstraint("domain_id", "grievance_id", "grievance_version", "id", "digest"),
    )
    op.create_table(
        "rag_historical_approvals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "domain_id", sa.String(36), sa.ForeignKey("rag_release_domains.id"), nullable=False
        ),
        sa.Column(
            "historical_id",
            sa.String(36),
            sa.ForeignKey("historical_grievances.id"),
            nullable=False,
        ),
        sa.Column("dataset_version", sa.String(128), nullable=False),
        sa.Column("policy_version", sa.String(128), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("active_slot", sa.Integer, nullable=True),
        sa.UniqueConstraint("domain_id", "historical_id", "active_slot"),
        sa.CheckConstraint(
            "((status = 'approved' AND active_slot IS NOT NULL AND active_slot = 1) OR (status = 'revoked' AND active_slot IS NULL))"
        ),
        sa.CheckConstraint("length(digest) = 64"),
        sa.UniqueConstraint("domain_id", "historical_id", "id", "digest"),
    )
    op.create_table(
        "rag_resolution_attestations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "domain_id", sa.String(36), sa.ForeignKey("rag_release_domains.id"), nullable=False
        ),
        sa.Column("historical_id", sa.String(36), nullable=False),
        sa.Column("document_revision", sa.String(36), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("active_slot", sa.Integer, nullable=True),
        sa.UniqueConstraint("domain_id", "historical_id", "document_revision", "active_slot"),
        sa.CheckConstraint(
            "((status = 'approved' AND active_slot IS NOT NULL AND active_slot = 1) OR (status = 'revoked' AND active_slot IS NULL))"
        ),
        sa.CheckConstraint("length(digest) = 64"),
        sa.UniqueConstraint("domain_id", "historical_id", "document_revision", "digest", "id"),
        sa.ForeignKeyConstraint(
            ["domain_id", "historical_id", "document_revision", "digest"],
            [
                "rag_historical_approvals.domain_id",
                "rag_historical_approvals.historical_id",
                "rag_historical_approvals.id",
                "rag_historical_approvals.digest",
            ],
        ),
    )
    op.create_table(
        "rag_release_receipts",
        sa.Column("decision_id", sa.String(36), primary_key=True),
        sa.Column(
            "audit_event_id", sa.String(36), sa.ForeignKey("audit_events.id"), nullable=False
        ),
        sa.Column("actor_id", sa.String(36), nullable=False),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("grievance_id", sa.String(36), sa.ForeignKey("grievances.id"), nullable=True),
        sa.Column("domain_id", sa.String(36), nullable=True),
        sa.Column("generation_id", sa.String(36), nullable=True),
        sa.Column("projection_revision", sa.String(36), nullable=True),
        sa.Column("projection_digest", sa.String(64), nullable=True),
        sa.Column("grievance_version", sa.BigInteger, nullable=True),
        sa.Column("actor_version", sa.BigInteger, nullable=True),
        sa.Column("domain_epoch", sa.BigInteger, nullable=True),
        sa.UniqueConstraint("audit_event_id"),
        sa.UniqueConstraint("decision_id", "outcome", "domain_id"),
        sa.ForeignKeyConstraint(
            ["domain_id", "generation_id"], ["rag_generations.domain_id", "rag_generations.id"]
        ),
        sa.ForeignKeyConstraint(
            [
                "domain_id",
                "grievance_id",
                "grievance_version",
                "projection_revision",
                "projection_digest",
            ],
            [
                "rag_query_projections.domain_id",
                "rag_query_projections.grievance_id",
                "rag_query_projections.grievance_version",
                "rag_query_projections.id",
                "rag_query_projections.digest",
            ],
        ),
        sa.CheckConstraint(
            "outcome IN ('advisory','insufficient_evidence','unavailable','denied')"
        ),
        sa.CheckConstraint(
            "(outcome = 'denied' AND grievance_id IS NULL) OR (outcome <> 'denied' AND grievance_id IS NOT NULL)"
        ),
        sa.CheckConstraint(
            "(outcome = 'advisory' AND domain_id IS NOT NULL AND generation_id IS NOT NULL AND projection_revision IS NOT NULL AND projection_digest IS NOT NULL AND grievance_version IS NOT NULL AND actor_version IS NOT NULL AND domain_epoch IS NOT NULL AND grievance_version > 0 AND actor_version > 0 AND domain_epoch > 0) OR (outcome <> 'advisory' AND domain_id IS NULL AND generation_id IS NULL AND projection_revision IS NULL AND projection_digest IS NULL AND grievance_version IS NULL AND actor_version IS NULL AND domain_epoch IS NULL)"
        ),
    )
    op.create_table(
        "rag_receipt_evidence",
        sa.Column("decision_id", sa.String(36), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("domain_id", sa.String(36), nullable=False),
        sa.Column("historical_id", sa.String(36), nullable=False),
        sa.Column("document_revision", sa.String(36), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("attestation_revision", sa.String(36), nullable=False),
        sa.UniqueConstraint("decision_id", "historical_id"),
        sa.CheckConstraint("outcome = 'advisory'"),
        sa.CheckConstraint("position BETWEEN 1 AND 50"),
        sa.ForeignKeyConstraint(
            ["decision_id", "outcome", "domain_id"],
            [
                "rag_release_receipts.decision_id",
                "rag_release_receipts.outcome",
                "rag_release_receipts.domain_id",
            ],
        ),
        sa.ForeignKeyConstraint(
            ["domain_id", "historical_id", "document_revision", "digest", "attestation_revision"],
            [
                "rag_resolution_attestations.domain_id",
                "rag_resolution_attestations.historical_id",
                "rag_resolution_attestations.document_revision",
                "rag_resolution_attestations.digest",
                "rag_resolution_attestations.id",
            ],
        ),
    )
    op.execute(
        "INSERT INTO actor_authorization_versions (actor_id, version) SELECT id, 1 FROM users"
    )
    domains = sa.table(
        "rag_release_domains",
        sa.column("id", sa.String),
        sa.column("dataset", sa.String),
        sa.column("epoch", sa.BigInteger),
        sa.column("status", sa.String),
    )
    op.bulk_insert(
        domains,
        [
            {
                "id": "10000000-0000-4000-8000-000000000001",
                "dataset": "official_historical",
                "epoch": 1,
                "status": "disabled",
            },
            {
                "id": "10000000-0000-4000-8000-000000000002",
                "dataset": "fictional_fixture",
                "epoch": 1,
                "status": "disabled",
            },
        ],
    )
    for table, field in (
        ("rag_release_domains", "epoch"),
        ("actor_authorization_versions", "version"),
    ):
        name = f"{table}_advance"
        if op.get_bind().dialect.name == "postgresql":
            op.execute(f"""CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN IF NEW.{field} <= OLD.{field} THEN RAISE EXCEPTION 'Version must advance'; END IF; RETURN NEW; END; $$""")
            op.execute(
                f"CREATE TRIGGER {name} BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
            )
        else:
            op.execute(f"""CREATE TRIGGER {name} BEFORE UPDATE ON {table}
                WHEN NEW.{field} <= OLD.{field} BEGIN SELECT RAISE(ABORT, 'Version must advance'); END""")


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM rag_release_receipts LIMIT 1")).first():
        raise RuntimeError("Retained release receipts require an approved retention procedure")
    op.drop_table("rag_receipt_evidence")
    op.drop_table("rag_release_receipts")
    op.drop_table("rag_resolution_attestations")
    op.drop_table("rag_historical_approvals")
    op.drop_table("rag_query_projections")
    op.drop_table("rag_generations")
    op.drop_table("actor_authorization_versions")
    op.drop_table("rag_release_domains")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION rag_release_domains_advance()")
        op.execute("DROP FUNCTION actor_authorization_versions_advance()")
