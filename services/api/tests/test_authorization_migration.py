"""Migration tests use disposable fictional databases."""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text

from app.db.session import create_db_engine


def test_upgrade_downgrade_preserves_existing_rows_and_unrelated_grants(tmp_path):
    path = tmp_path / "fictional-migration.sqlite"
    url = f"sqlite:///{path.as_posix()}"
    env = os.environ.copy()
    env.update({"SAMADHAN_DATABASE_URL": url, "SAMADHAN_AUTH_ENABLED": "false"})

    def migrate(*args, success=True):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=Path(__file__).resolve().parents[3],
            env=env,
            capture_output=True,
            text=True,
        )
        assert (result.returncode == 0) is success, result.stdout + result.stderr

    migrate("upgrade", "60bab2a3c2bb")
    engine = create_db_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO departments (id, external_id, name, source_payload) VALUES ('d1', 'fixture-d1', 'Fictional', '{}')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO categories (id, external_id, name, responsible_department_id, source_payload) VALUES ('c1', 'fixture-c1', 'Fictional', 'd1', '{}')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO historical_grievances (id, external_id, category_id, department_id, source_payload) VALUES ('h1', 'fixture-h1', 'c1', 'd1', '{}')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name) VALUES ('u1', 'fictional@example.invalid', 'fictional-hash', 'Fictional')"
            )
        )
    migrate("upgrade", "head")
    with engine.begin() as connection:
        assert connection.execute(text("SELECT count(*) FROM role_permissions")).scalar_one() == 9
        assert connection.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
        assert (
            connection.execute(text("SELECT count(*) FROM historical_grievances")).scalar_one() == 1
        )
        connection.execute(
            text(
                "INSERT INTO role_permissions (role_id, permission_id) VALUES ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-9000-000000000007')"
            )
        )
    migrate("check")
    migrate("downgrade", "60bab2a3c2bb")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM role_permissions")).scalar_one() == 1
        assert (
            connection.execute(text("SELECT count(*) FROM historical_grievances")).scalar_one() == 1
        )
        assert connection.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
    migrate("upgrade", "head")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM role_permissions")).scalar_one() == 10
    engine.dispose()


def test_missing_required_definition_fails_without_partial_grants(tmp_path):
    path = tmp_path / "fictional-missing.sqlite"
    url = f"sqlite:///{path.as_posix()}"
    env = os.environ.copy()
    env.update({"SAMADHAN_DATABASE_URL": url, "SAMADHAN_AUTH_ENABLED": "false"})
    root = Path(__file__).resolve().parents[3]
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "60bab2a3c2bb"],
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
    )
    engine = create_db_engine(url)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM permissions WHERE code = 'audit.read'"))
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0 and "Required permission definition" in result.stderr
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM role_permissions")).scalar_one() == 0
    engine.dispose()
