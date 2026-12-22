"""Migration exercise with fictional legacy data in a disposable database."""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, text


def test_upgrade_preserves_legacy_and_round_trips(tmp_path):
    root = Path(__file__).resolve().parents[3]
    database = tmp_path / "fictional-migration.sqlite"
    env = os.environ.copy()
    env["SAMADHAN_DATABASE_URL"] = f"sqlite:///{database.as_posix()}"

    def run(*args):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert result.returncode == 0, result.stdout + result.stderr

    run("upgrade", "c3f9a42e10d7")
    engine = create_engine(env["SAMADHAN_DATABASE_URL"])
    with engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO departments (id, external_id, name, source_payload) VALUES ('d', 'fictional-d', 'Fictional', '{}')"
            )
        )
        db.execute(
            text(
                "INSERT INTO categories (id, external_id, name, responsible_department_id, source_payload) VALUES ('c', 'fictional-c', 'Fictional', 'd', '{}')"
            )
        )
        db.execute(
            text(
                "INSERT INTO historical_grievances (id, external_id, category_id, department_id, source_payload) VALUES ('h', 'fictional-h', 'c', 'd', '{}')"
            )
        )
        db.execute(
            text(
                "INSERT INTO grievances (id, reference, status) VALUES ('g', 'fictional-legacy', 'legacy-status')"
            )
        )
        db.execute(
            text(
                "INSERT INTO audit_events (id, action, target_type, target_id, reason) VALUES ('a', 'legacy', 'system', 'legacy', 'legacy')"
            )
        )
        db.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name) VALUES ('u', 'fictional@example.invalid', 'fixture', 'Fictional')"
            )
        )
    run("upgrade", "head")
    schema = inspect(engine)
    assert {"grievance_drafts", "grievance_status_events"} <= set(schema.get_table_names())
    assert {"owner_id", "department_id", "category_id", "source_draft_id", "version"} <= {
        c["name"] for c in schema.get_columns("grievances")
    }
    assert len(schema.get_foreign_keys("grievances")) == 4
    assert any(
        constraint["column_names"] == ["source_draft_id"]
        for constraint in schema.get_unique_constraints("grievances")
    )
    assert {"ck_grievances_managed_required", "ck_grievances_privacy_review"} <= {
        constraint["name"] for constraint in schema.get_check_constraints("grievances")
    }
    assert {
        "ix_grievances_owner_id",
        "ix_grievances_category_id",
        "ix_grievances_department_id",
    } <= {i["name"] for i in schema.get_indexes("grievances")}
    with engine.connect() as db:
        row = db.execute(
            text(
                "SELECT reference, status, owner_id, category_id, department_id, human_review_required FROM grievances WHERE id = 'g' "
            )
        ).one()
        assert tuple(row) == ("fictional-legacy", "legacy-status", None, None, None, 1)
        for table in (
            "users",
            "departments",
            "categories",
            "historical_grievances",
            "audit_events",
        ):
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 1
        assert db.scalar(text("SELECT count(*) FROM grievance_status_events")) == 0
    run("check")
    run("downgrade", "c3f9a42e10d7")
    assert "grievance_drafts" not in inspect(engine).get_table_names()
    with engine.connect() as db:
        assert db.scalar(text("SELECT status FROM grievances WHERE id = 'g'")) == "legacy-status"
    run("upgrade", "head")
    run("check")
    engine.dispose()
