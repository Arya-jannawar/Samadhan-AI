from pathlib import Path
from uuid import UUID

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient

from app.core.errors import DomainError
from app.db.session import get_db
from app.main import create_app


def test_health_correlation_errors_and_session_cleanup():
    app = create_app()
    closed = []

    class Database:
        def execute(self, _):
            return self

        def scalars(self):
            root = Path(__file__).resolve().parents[3]
            config = Config(str(root / "alembic.ini"))
            config.set_main_option("script_location", str(root / "services/api/alembic"))
            return iter(ScriptDirectory.from_config(config).get_heads())

    def database():
        try:
            yield Database()
        finally:
            closed.append(True)

    app.dependency_overrides[get_db] = database

    @app.get("/domain")
    def domain():
        raise DomainError("bad_input", "Invalid request", 422)

    @app.get("/unexpected")
    def unexpected():
        raise RuntimeError("fictional-password C:/private/path")

    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/api/v1/health/live").status_code == 200
    ready = client.get("/api/v1/health/ready", headers={"X-Correlation-ID": "trace-123"})
    assert (
        ready.status_code == 200
        and str(UUID(ready.headers["X-Correlation-ID"])) == ready.headers["X-Correlation-ID"]
    )
    assert ready.headers["X-Correlation-ID"] != "trace-123"
    assert closed == [True]
    for value in ("bad id", "a" * 100, str(UUID(int=1)), "valid-looking-id"):
        assert (
            client.get("/api/v1/health/live", headers={"X-Correlation-ID": value}).headers[
                "X-Correlation-ID"
            ]
            != value
        )
    assert client.get("/api/v1/health/live").headers["X-Correlation-ID"]
    result = client.get("/domain")
    assert result.status_code == 422 and result.json()["detail"] == "Invalid request"
    assert result.json()["correlation_id"] == result.headers["X-Correlation-ID"]
    result = client.get("/unexpected")
    assert (
        result.status_code == 500
        and "fictional-password" not in result.text
        and "private" not in result.text
    )
    assert result.json()["correlation_id"] == result.headers["X-Correlation-ID"]


def test_readiness_database_failure_closes_session():
    app = create_app()
    closed = []

    class Broken:
        def execute(self, _):
            raise RuntimeError("fictional database credentials")

    def database():
        try:
            yield Broken()
        finally:
            closed.append(True)

    app.dependency_overrides[get_db] = database
    result = TestClient(app).get("/api/v1/health/ready")
    assert result.status_code == 503 and "credentials" not in result.text
    assert result.json()["correlation_id"] == result.headers["X-Correlation-ID"]
    assert closed == [True]
