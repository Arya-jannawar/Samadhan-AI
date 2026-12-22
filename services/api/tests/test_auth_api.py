"""Fictional identities in a disposable migrated database."""

import base64
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.auth import auth_settings
from app.core.config import Settings
from app.core.email import normalize_email
from app.core.logging import JsonFormatter
from app.db.session import create_db_engine, get_db
from app.main import create_app
from app.models import Role, User, UserRole


def test_email_normalization_and_internationalized_local_part():
    assert normalize_email("  Fictional@BÜCHER.de  ") == "fictional@xn--bcher-kva.de"
    with pytest.raises(ValueError):
        normalize_email("üser@example.com")


@pytest.fixture
def auth_context(tmp_path):
    url = f"sqlite:///{(tmp_path / 'fictional-auth.sqlite').as_posix()}"
    env = os.environ.copy()
    env["SAMADHAN_DATABASE_URL"] = url
    env["SAMADHAN_AUTH_ENABLED"] = "false"
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[3],
        env=env,
        check=True,
        capture_output=True,
    )
    engine = create_db_engine(url)
    config = Settings(
        _env_file=None,
        auth_enabled=True,
        jwt_secret=base64.urlsafe_b64encode(bytes(range(32))).decode(),
    )
    app = create_app()

    def get_test_db():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_db] = get_test_db
    app.dependency_overrides[auth_settings] = lambda: config
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, engine
    engine.dispose()


def test_registration_login_me_and_no_privilege_injection(auth_context):
    client, engine = auth_context
    payload = {
        "email": "  Fictional@EXAMPLE.COM  ",
        "password": "fictional passphrase 123",
        "display_name": " Fictional ",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    assert set(response.json()) == {"id", "email", "display_name"}
    assert response.json()["email"] == "fictional@example.com"
    with Session(engine) as session:
        user = session.scalar(select(User))
        assert (
            user.password_hash.startswith("$argon2id$")
            and user.password_hash != payload["password"]
        )
        assignment = session.scalar(select(UserRole))
        assert (
            session.get(Role, assignment.role_id).code == "citizen"
            and assignment.department_id is None
        )
    duplicate = client.post("/api/v1/auth/register", json=payload)
    assert duplicate.status_code == 409 and "Fictional" not in duplicate.text
    for field in ("role", "permissions", "department_id", "is_admin", "is_active"):
        assert (
            client.post("/api/v1/auth/register", json={**payload, field: "fake"}).status_code == 422
        )
    assert client.post("/api/v1/auth/register", json={**payload, "email": "bad"}).status_code == 422
    login = client.post(
        "/api/v1/auth/login", json={"email": payload["email"], "password": payload["password"]}
    )
    assert login.status_code == 200 and login.json()["expires_in"] == 900
    token = login.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and set(me.json()) == {"id", "email", "display_name"}
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Basic bad"}).status_code == 401
    assert client.get("/api/v1/health/live").status_code == 200


def test_generic_login_and_disabled_deleted_account(auth_context):
    client, engine = auth_context
    payload = {
        "email": "fictional@example.com",
        "password": "fictional passphrase 123",
        "display_name": "Fictional",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    token = client.post(
        "/api/v1/auth/login", json={"email": payload["email"], "password": payload["password"]}
    ).json()["access_token"]
    wrong = client.post(
        "/api/v1/auth/login", json={"email": payload["email"], "password": "incorrect fictional"}
    )
    missing = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@example.com", "password": payload["password"]},
    )
    assert wrong.status_code == missing.status_code == 401 and wrong.json() == missing.json()
    with Session(engine) as session:
        user = session.scalar(select(User))
        user.is_active = False
        session.commit()
    disabled = client.post(
        "/api/v1/auth/login", json={"email": payload["email"], "password": payload["password"]}
    )
    assert disabled.status_code == 401 and disabled.json() == wrong.json()
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )
    with Session(engine) as session:
        session.execute(delete(UserRole))
        session.execute(delete(User))
        session.commit()
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )


def test_missing_citizen_role_rolls_back_and_secrets_not_logged(auth_context):
    client, engine = auth_context
    with Session(engine) as session:
        session.execute(delete(Role).where(Role.code == "citizen"))
        session.commit()
    records = []

    class Collector(logging.Handler):
        def emit(self, record):
            records.append(self.format(record))

    handler = Collector()
    log = logging.getLogger("app")
    log.addHandler(handler)
    try:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "fictional@example.com",
                "password": "fictional passphrase 123",
                "display_name": "Fictional",
            },
        )
        assert response.status_code == 503
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer fictional-token-value"})
    finally:
        log.removeHandler(handler)
    assert not any(
        "fictional passphrase" in row or "fictional-token-value" in row for row in records
    )
    with Session(engine) as session:
        assert session.scalar(select(User)) is None and session.scalar(select(UserRole)) is None


def test_role_insert_failure_rolls_back_user(auth_context):
    client, engine = auth_context

    def fail_assignment(*_):
        raise IntegrityError("fictional", {}, Exception("fictional"))

    event.listen(UserRole, "before_insert", fail_assignment)
    try:
        result = client.post(
            "/api/v1/auth/register",
            json={
                "email": "fictional@example.com",
                "password": "fictional passphrase 123",
                "display_name": "Fictional",
            },
        )
        assert result.status_code == 409
    finally:
        event.remove(UserRole, "before_insert", fail_assignment)
    with Session(engine) as session:
        assert session.scalar(select(User)) is None and session.scalar(select(UserRole)) is None


def test_invalid_bearer_and_validation_do_not_echo_sensitive_input(auth_context):
    client, _ = auth_context
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-valid-token"})
    assert response.status_code == 401 and response.headers["WWW-Authenticate"] == "Bearer"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "invalid",
            "password": "fictional-secret",
            "display_name": "Fictional",
            "role": "secret-injected-role",
        },
    )
    assert (
        response.status_code == 422
        and "fictional-secret" not in response.text
        and "secret-injected-role" not in response.text
    )


def test_real_auth_events_do_not_log_fictional_credentials(auth_context):
    client, engine = auth_context
    output = []

    class Collector(logging.Handler):
        def emit(self, record):
            output.append(self.format(record))

    handler = Collector()
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app")
    logger.addHandler(handler)
    payload = {
        "email": "fictional@example.com",
        "password": "fictional passphrase 123",
        "display_name": "Fictional",
    }
    try:
        assert client.post("/api/v1/auth/register", json=payload).status_code == 201
        result = client.post(
            "/api/v1/auth/login", json={"email": payload["email"], "password": payload["password"]}
        )
        assert result.status_code == 200
        token = result.json()["access_token"]
        with Session(engine) as session:
            password_hash = session.scalar(select(User)).password_hash
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
            == 200
        )
    finally:
        logger.removeHandler(handler)
    emitted = "\n".join(output)
    assert "registration_success" in emitted and "login_success" in emitted
    assert all(
        secret not in emitted
        for secret in (payload["password"], payload["email"], password_hash, token)
    )
