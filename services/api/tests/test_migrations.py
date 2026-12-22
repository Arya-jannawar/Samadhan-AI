"""Exercise migrations using a disposable database, never the configured database."""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect


def test_upgrade_downgrade_and_schema_consistency(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[3]
    database = tmp_path / "migration.sqlite"
    env = os.environ.copy()
    env["SAMADHAN_DATABASE_URL"] = f"sqlite:///{database.as_posix()}"

    def run(*args: str) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert result.returncode == 0, (
            f"Alembic {args} failed ({result.returncode}):\n{result.stdout}\n{result.stderr}"
        )

    engine = create_engine(env["SAMADHAN_DATABASE_URL"])
    tables = {
        "departments",
        "categories",
        "historical_grievances",
        "grievances",
        "dataset_import_runs",
        "audit_events",
    }
    run("upgrade", "head")
    inspector = inspect(engine)
    assert tables <= set(inspector.get_table_names())
    assert len(inspector.get_foreign_keys("categories")) == 1
    assert len(inspector.get_foreign_keys("historical_grievances")) == 2
    for table in (
        "departments",
        "categories",
        "historical_grievances",
        "grievances",
        "dataset_import_runs",
    ):
        assert inspector.get_unique_constraints(table)
    run("current")
    run("check")
    run("downgrade", "base")
    assert not tables.intersection(inspect(engine).get_table_names())
    run("upgrade", "head")
    assert tables <= set(inspect(engine).get_table_names())
    run("check")
    engine.dispose()
