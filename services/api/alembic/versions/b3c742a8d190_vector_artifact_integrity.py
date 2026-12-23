"""Bind new SQLite vector snapshots to retained SQL generation records."""

import sqlalchemy as sa

from alembic import op

revision = "b3c742a8d190"
down_revision = "9da14f0cb681"
branch_labels = None
depends_on = None

TABLE = "rag_generation_integrity"
DESCRIPTOR = (
    "id, domain_id, dataset_version, policy_version, model_id, index_version, "
    "contract_version, dimensions, row_count, model_revision"
)


def upgrade():
    op.create_table(
        TABLE,
        sa.Column(
            "generation_id", sa.String(36), sa.ForeignKey("rag_generations.id"), primary_key=True
        ),
        sa.Column("artifact_format", sa.String(32), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("manifest_sha256", sa.String(64), nullable=False),
        sa.CheckConstraint("artifact_format = 'sqlite-f32le-v1'"),
        sa.CheckConstraint("length(artifact_sha256) = 64 AND length(manifest_sha256) = 64"),
    )
    if op.get_bind().dialect.name == "sqlite":
        for name, operation, table, condition in (
            ("vector_seal_update", "UPDATE", TABLE, ""),
            ("vector_seal_delete", "DELETE", TABLE, ""),
            (
                "vector_seal_replace",
                "INSERT",
                TABLE,
                f"WHEN EXISTS (SELECT 1 FROM {TABLE} WHERE generation_id=NEW.generation_id)",
            ),
            (
                "vector_descriptor_update",
                f"UPDATE OF {DESCRIPTOR}",
                "rag_generations",
                f"WHEN EXISTS (SELECT 1 FROM {TABLE} WHERE generation_id=OLD.id)",
            ),
            (
                "vector_descriptor_replace",
                "INSERT",
                "rag_generations",
                f"WHEN EXISTS (SELECT 1 FROM {TABLE} WHERE generation_id=NEW.id)",
            ),
        ):
            op.execute(
                f"CREATE TRIGGER {name} BEFORE {operation} ON {table} {condition} BEGIN SELECT RAISE(ABORT,'immutable vector generation'); END"
            )
    elif op.get_bind().dialect.name == "postgresql":
        op.execute("""CREATE FUNCTION reject_vector_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'immutable vector generation'; END; $$""")
        op.execute(
            f"CREATE TRIGGER vector_seal_mutation BEFORE UPDATE OR DELETE ON {TABLE} FOR EACH ROW EXECUTE FUNCTION reject_vector_mutation()"
        )
        op.execute(f"""CREATE FUNCTION guard_vector_descriptor() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN IF EXISTS (SELECT 1 FROM {TABLE} WHERE generation_id=OLD.id) THEN
            RAISE EXCEPTION 'immutable vector generation'; END IF; RETURN NEW; END; $$""")
        op.execute(
            f"CREATE TRIGGER vector_descriptor_update BEFORE UPDATE OF {DESCRIPTOR} ON rag_generations FOR EACH ROW EXECUTE FUNCTION guard_vector_descriptor()"
        )
    else:
        raise RuntimeError("Unsupported vector seal database")


def downgrade():
    if op.get_bind().scalar(sa.text(f"SELECT count(*) FROM {TABLE}")):
        raise RuntimeError("Retained vector integrity records prevent downgrade")
    if op.get_bind().dialect.name == "sqlite":
        for name in ("vector_descriptor_update", "vector_descriptor_replace"):
            op.execute(f"DROP TRIGGER {name}")
    else:
        op.execute("DROP TRIGGER vector_descriptor_update ON rag_generations")
        op.execute("DROP FUNCTION guard_vector_descriptor()")
    op.drop_table(TABLE)
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION reject_vector_mutation()")
