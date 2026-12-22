"""Supersession migration validation with fictional data in disposable SQLite files."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

ROOT = Path(__file__).resolve().parents[3]


def runner(path):
    env = os.environ.copy()
    env["SAMADHAN_DATABASE_URL"] = f"sqlite:///{path.as_posix()}"

    def run(*args, expected=0):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert (result.returncode == 0) is (expected == 0), result.stdout + result.stderr
        return result

    return run, create_engine(env["SAMADHAN_DATABASE_URL"])


def test_upgrade_preserves_old_answers_and_downgrade_protects_history(tmp_path):
    run, engine = runner(tmp_path / "fictional-history.sqlite")
    run("upgrade", "a48f2b63091c")
    with engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name) VALUES ('fictional-user', 'fictional@example.invalid', 'fixture', 'Fictional')"
            )
        )
        db.execute(
            text(
                "INSERT INTO grievance_drafts (id, owner_id, complaint_text, language) VALUES ('fictional-draft', 'fictional-user', 'Fictional complaint', 'en')"
            )
        )
        db.execute(
            text(
                "INSERT INTO clarification_answers (id, draft_id, question_type, language, answer, is_unknown, created_at) VALUES ('old', 'fictional-draft', 'locality', 'en', 'Fictional old area', false, CURRENT_TIMESTAMP)"
            )
        )
    run("upgrade", "head")
    run("check")
    with engine.begin() as db:
        assert db.execute(
            text("SELECT answer, superseded_at FROM clarification_answers WHERE id = 'old'")
        ).one() == ("Fictional old area", None)
        with pytest.raises(IntegrityError):
            db.execute(
                text(
                    "INSERT INTO clarification_answers (id, draft_id, question_type, language, answer, is_unknown, created_at) VALUES ('duplicate', 'fictional-draft', 'locality', 'en', 'Fictional duplicate', false, CURRENT_TIMESTAMP)"
                )
            )
    with engine.begin() as db:
        db.execute(
            text(
                "UPDATE clarification_answers SET superseded_at = CURRENT_TIMESTAMP WHERE id = 'old'"
            )
        )
    result = run("downgrade", "a48f2b63091c", expected=1)
    assert "historical clarification answers require preservation" in result.stderr
    with engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO clarification_answers (id, draft_id, question_type, language, answer, is_unknown, created_at) VALUES ('new', 'fictional-draft', 'locality', 'en', 'Fictional new area', false, CURRENT_TIMESTAMP)"
            )
        )
    result = run("downgrade", "a48f2b63091c", expected=1)
    assert "historical clarification answers require preservation" in result.stderr
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM clarification_answers")) == 2
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "d19b4c82e713"
    assert "superseded_at" in {
        column["name"] for column in inspect(engine).get_columns("clarification_answers")
    }
    engine.dispose()


def test_empty_database_upgrade_downgrade_reupgrade(tmp_path):
    run, engine = runner(tmp_path / "fictional-roundtrip.sqlite")
    run("upgrade", "head")
    run("check")
    run("downgrade", "a48f2b63091c")
    assert "superseded_at" not in {
        column["name"] for column in inspect(engine).get_columns("clarification_answers")
    }
    run("upgrade", "head")
    run("check")
    engine.dispose()
