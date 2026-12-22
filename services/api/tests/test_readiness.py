"""Readiness checks use disposable SQLite databases only."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import create_db_engine, get_db
from app.main import create_app


@pytest.mark.parametrize("state", ["current", "outdated", "missing", "unexpected", "unavailable"])
def test_readiness_requires_current_revision(tmp_path, state):
    path = tmp_path / "fictional-readiness.sqlite"
    url = f"sqlite:///{path.as_posix()}"
    env = os.environ.copy()
    env.update({"SAMADHAN_DATABASE_URL": url, "SAMADHAN_AUTH_ENABLED": "false"})
    if state not in {"missing", "unavailable"}:
        revision = "b7e4a19c5d20" if state == "outdated" else "head"
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision],
            cwd=Path(__file__).resolve().parents[3],
            env=env,
            check=True,
            capture_output=True,
        )
    engine = create_db_engine(url)
    if state == "unexpected":
        with engine.begin() as connection:
            connection.execute(text("UPDATE alembic_version SET version_num = 'unexpected'"))
    app = create_app()

    def db():
        if state == "unavailable":

            class Broken:
                def execute(self, _):
                    raise RuntimeError("fictional-secret C:/private/path")

            yield Broken()
        else:
            with Session(engine) as session:
                yield session

    app.dependency_overrides[get_db] = db
    with TestClient(app) as client:
        assert client.get("/api/v1/health/live").status_code == 200
        response = client.get("/api/v1/health/ready")
        assert response.status_code == (200 if state == "current" else 503)
        assert "fictional-secret" not in response.text and "private" not in response.text
    engine.dispose()
