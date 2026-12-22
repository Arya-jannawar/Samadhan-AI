"""Fictional identities and resources only; no business endpoints are exposed."""

import base64
import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.v1.auth import auth_settings
from app.api.v1.authorization import (
    require_department_permission,
    require_global_permission,
    require_owned_resource,
)
from app.core.config import Settings
from app.core.logging import JsonFormatter
from app.core.tokens import create_access_token
from app.db.session import create_db_engine, get_db
from app.main import create_app
from app.models import Department, Permission, Role, RolePermission, User, UserRole
from app.services.authorization import ROLE_PERMISSIONS, authorize


@pytest.fixture(scope="module")
def migrated_template(tmp_path_factory):
    path = tmp_path_factory.mktemp("fictional_authz_template") / "template.sqlite"
    env = os.environ.copy()
    env["SAMADHAN_DATABASE_URL"] = f"sqlite:///{path.as_posix()}"
    env["SAMADHAN_AUTH_ENABLED"] = "false"
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[3],
        env=env,
        check=True,
        capture_output=True,
    )
    return path


@pytest.fixture
def database(migrated_template, tmp_path):
    path = tmp_path / "isolated.sqlite"
    shutil.copyfile(migrated_template, path)
    engine = create_db_engine(f"sqlite:///{path.as_posix()}")
    with Session(engine, expire_on_commit=False) as session:
        yield session, engine
    engine.dispose()


def make_user(session, *assignments):
    user = User(
        email=f"fictional-{len(list(session.scalars(select(User))))}@example.com",
        password_hash="fictional-hash",
        display_name="Fictional",
    )
    session.add(user)
    session.flush()
    roles = {role.code: role for role in session.scalars(select(Role))}
    for code, department in assignments:
        role = roles[code]
        session.add(
            UserRole(
                user_id=user.id,
                role_id=role.id,
                scope_type=role.scope_type,
                department_id=department,
            )
        )
    session.commit()
    return user


def departments(session):
    items = [
        Department(external_id=f"fictional-dept-{i}", name="Fictional", source_payload={})
        for i in range(2)
    ]
    session.add_all(items)
    session.commit()
    return [item.id for item in items]


def test_migration_has_exact_matrix_and_no_users(database):
    session, _ = database
    rows = session.execute(
        select(Role.code, Permission.code)
        .join(RolePermission, Role.id == RolePermission.role_id)
        .join(Permission, Permission.id == RolePermission.permission_id)
    ).all()
    assert set(rows) == {
        (role, permission)
        for role, permissions in ROLE_PERMISSIONS.items()
        for permission in permissions
    }
    assert session.scalar(select(func.count()).select_from(User)) == 0


def test_role_scope_matrix_ownership_and_live_revocation(database):
    session, _ = database
    a, b = departments(session)
    citizen = make_user(session, ("citizen", None))
    officer = make_user(session, ("officer", a))
    admin = make_user(session, ("department_admin", a))
    system = make_user(session, ("system_admin", None))
    nobody = make_user(session)
    assert authorize(session, citizen.id, "grievance.create_own").allowed
    assert authorize(session, citizen.id, "grievance.read_own", owner_id=citizen.id).allowed
    assert not authorize(session, citizen.id, "grievance.read_own", owner_id=officer.id).allowed
    assert not authorize(session, citizen.id, "grievance.read_own").allowed
    assert not authorize(session, citizen.id, "grievance.read_department", department_id=a).allowed
    assert authorize(session, officer.id, "grievance.read_department", department_id=a).allowed
    assert not authorize(session, officer.id, "grievance.read_department", department_id=b).allowed
    assert not authorize(session, officer.id, "grievance.read_department").allowed
    assert not authorize(
        session, officer.id, "grievance.read_department", department_id="missing"
    ).allowed
    assert authorize(session, admin.id, "department.manage_assignments", department_id=a).allowed
    assert not authorize(
        session, admin.id, "department.manage_assignments", department_id=b
    ).allowed
    assert not authorize(session, admin.id, "system.manage_configuration").allowed
    assert authorize(session, system.id, "system.manage_configuration").allowed
    assert authorize(session, system.id, "audit.read").allowed
    assert not authorize(session, system.id, "grievance.read_department", department_id=a).allowed
    assert not authorize(session, nobody.id, "audit.read").allowed
    assert not authorize(session, officer.id, "unknown.permission").allowed
    role = session.scalar(select(Role).where(Role.code == "officer"))
    session.add(
        UserRole(user_id=officer.id, role_id=role.id, scope_type="department", department_id=b)
    )
    session.commit()
    assert authorize(session, officer.id, "grievance.update_department", department_id=b).allowed
    # A privileged department assignment in A must not authorize management in B.
    admin_role = session.scalar(select(Role).where(Role.code == "department_admin"))
    session.add(
        UserRole(
            user_id=officer.id, role_id=admin_role.id, scope_type="department", department_id=a
        )
    )
    session.commit()
    assert authorize(session, officer.id, "department.manage_assignments", department_id=a).allowed
    assert not authorize(
        session, officer.id, "department.manage_assignments", department_id=b
    ).allowed
    permission = session.scalar(
        select(Permission).where(Permission.code == "grievance.read_department")
    )
    session.execute(
        delete(RolePermission).where(
            RolePermission.role_id == role.id, RolePermission.permission_id == permission.id
        )
    )
    session.commit()
    assert not authorize(session, officer.id, "grievance.read_department", department_id=b).allowed
    session.execute(
        delete(UserRole).where(UserRole.user_id == officer.id, UserRole.role_id == admin_role.id)
    )
    session.commit()
    assert not authorize(
        session, officer.id, "department.manage_assignments", department_id=a
    ).allowed
    system.is_active = False
    session.commit()
    assert not authorize(session, system.id, "audit.read").allowed
    assert not authorize(session, "deleted-fictional-user", "audit.read").allowed


def test_unexpected_database_grant_cannot_bypass_policy(database):
    session, _ = database
    citizen = make_user(session, ("citizen", None))
    role = session.scalar(select(Role).where(Role.code == "citizen"))
    permission = session.scalar(
        select(Permission).where(Permission.code == "system.manage_configuration")
    )
    session.add(RolePermission(role_id=role.id, permission_id=permission.id))
    session.commit()
    assert not authorize(session, citizen.id, "system.manage_configuration").allowed


def test_fastapi_guards_use_server_loaded_resources_and_safe_logs(database):
    session, engine = database
    a, b = departments(session)
    citizen = make_user(session, ("citizen", None))
    officer = make_user(session, ("officer", a))
    config = Settings(
        _env_file=None,
        auth_enabled=True,
        jwt_secret=base64.urlsafe_b64encode(bytes(range(32))).decode(),
    )
    app = create_app()

    def db():
        with Session(engine, expire_on_commit=False) as value:
            yield value

    app.dependency_overrides[get_db] = db
    app.dependency_overrides[auth_settings] = lambda: config
    resources = {
        "mine": SimpleNamespace(owner_id=citizen.id, department_id=a),
        "other": SimpleNamespace(owner_id="other-fictional", department_id=b),
        "missing-owner": SimpleNamespace(owner_id=None, department_id=a),
    }

    def load_resource(resource_id: str):
        return resources[resource_id]

    @app.get("/fictional/own/{resource_id}")
    def own(
        user: Annotated[User, Depends(require_owned_resource("grievance.read_own", load_resource))],
    ):
        return {"ok": True}

    @app.get("/fictional/department/{resource_id}")
    def department(
        user: Annotated[
            User, Depends(require_department_permission("grievance.read_department", load_resource))
        ],
    ):
        return {"ok": True}

    @app.get("/fictional/global")
    def global_route(user: Annotated[User, Depends(require_global_permission("audit.read"))]):
        return {"ok": True}

    output = []

    class Collector(logging.Handler):
        def emit(self, record):
            output.append(json.loads(self.format(record)))

    handler = Collector()
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app")
    logger.addHandler(handler)
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            citizen_headers = {
                "Authorization": "Bearer " + create_access_token(citizen.id, config),
                "X-Correlation-ID": "fixture-authz",
            }
            officer_headers = {
                "Authorization": "Bearer " + create_access_token(officer.id, config),
                "X-Correlation-ID": "fixture-authz",
            }
            assert client.get("/fictional/global").status_code == 401
            assert (
                client.get(
                    "/fictional/global", headers={"Authorization": "Bearer invalid"}
                ).status_code
                == 401
            )
            assert client.get("/fictional/global", headers=citizen_headers).status_code == 403
            own_response = client.get("/fictional/own/mine", headers=citizen_headers)
            assert own_response.status_code == 200
            assert (
                client.get(
                    "/fictional/own/other", headers=citizen_headers, params={"owner_id": citizen.id}
                ).status_code
                == 403
            )
            assert (
                client.get("/fictional/own/missing-owner", headers=citizen_headers).status_code
                == 403
            )
            assert (
                client.get("/fictional/department/mine", headers=officer_headers).status_code == 200
            )
            assert (
                client.get(
                    "/fictional/department/other",
                    headers=officer_headers,
                    params={"department_id": a},
                ).status_code
                == 403
            )
    finally:
        logger.removeHandler(handler)
    assert any(
        item["event"] == "authorization_allowed"
        and item["correlation_id"] == own_response.headers["X-Correlation-ID"]
        for item in output
    )
    assert any(
        item["event"] == "authorization_denied"
        and item["reason"] in {"permission_denied", "ownership_required"}
        for item in output
    )
    assert "fictional-hash" not in json.dumps(output) and "Authorization" not in json.dumps(output)


def test_guard_rejects_mismatched_scope():
    with pytest.raises(ValueError):
        require_global_permission("grievance.read_own")
    with pytest.raises(ValueError):
        require_department_permission("audit.read", lambda: None)
    with pytest.raises(ValueError):
        require_owned_resource("system.manage_configuration", lambda: None)
