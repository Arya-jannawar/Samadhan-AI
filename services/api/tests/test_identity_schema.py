"""Fictional schema tests; these do not test authentication or authorization."""

import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import create_db_engine
from app.models import AuditEvent, Department, Permission, Role, RolePermission, User, UserRole


@pytest.fixture
def database(tmp_path):
    url = f"sqlite:///{(tmp_path / 'identity.sqlite').as_posix()}"
    env = os.environ.copy()
    env["SAMADHAN_DATABASE_URL"] = url
    root = Path(__file__).resolve().parents[3]

    def migrate(*args):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    engine = create_db_engine(url)
    yield engine, migrate
    engine.dispose()


def test_existing_data_upgrade_and_downgrade(database):
    engine, migrate = database
    migrate("upgrade", "439d4e1f51a7")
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
                "INSERT INTO audit_events (id, action, target_type, target_id, reason) VALUES ('a1', 'fixture', 'case', 'fixture', 'fictional')"
            )
        )
    migrate("upgrade", "head")
    assert {"users", "roles", "permissions", "user_roles", "role_permissions"} <= set(
        inspect(engine).get_table_names()
    )
    with Session(engine) as session:
        assert session.execute(text("SELECT count(*) FROM historical_grievances")).scalar_one() == 1
        assert session.get(AuditEvent, "a1").created_at is None
        assert set(session.scalars(select(Role.code))) == {
            "citizen",
            "officer",
            "department_admin",
            "system_admin",
        }
        assert len(list(session.scalars(select(Permission)))) == 7
    migrate("check")
    migrate("downgrade", "439d4e1f51a7")
    assert "users" not in inspect(engine).get_table_names()
    with engine.connect() as connection:
        assert (
            connection.execute(text("SELECT count(*) FROM historical_grievances")).scalar_one() == 1
        )
    migrate("upgrade", "head")
    migrate("check")


def test_users_scope_constraints_and_rollback(database):
    engine, migrate = database
    migrate("upgrade", "head")
    with Session(engine) as session:
        user = User(
            email="fictional@example.invalid",
            password_hash="fictional-hash-marker",
            display_name="Fictional",
        )
        departments = [
            Department(external_id=f"fictional-{i}", name="Fictional", source_payload={})
            for i in (1, 2)
        ]
        session.add_all([user, *departments])
        session.commit()
        officer = session.scalar(select(Role).where(Role.code == "officer"))
        citizen = session.scalar(select(Role).where(Role.code == "citizen"))
        session.add_all(
            [
                UserRole(
                    user_id=user.id, role_id=officer.id, scope_type="department", department_id=d.id
                )
                for d in departments
            ]
        )
        session.add(UserRole(user_id=user.id, role_id=citizen.id, scope_type="global"))
        session.commit()
        assert len(list(session.scalars(select(UserRole)))) == 3
        session.add(
            User(
                email="rollback@example.invalid",
                password_hash="fictional-hash-marker",
                display_name="Fictional",
            )
        )
        session.flush()
        session.rollback()
        assert session.scalar(select(User).where(User.email == "rollback@example.invalid")) is None
        for assignment in [
            UserRole(user_id=user.id, role_id=officer.id, scope_type="department"),
            UserRole(user_id=user.id, role_id=officer.id, scope_type="global"),
            UserRole(
                user_id=user.id,
                role_id=officer.id,
                scope_type="department",
                department_id="missing",
            ),
            UserRole(
                user_id=user.id,
                role_id=citizen.id,
                scope_type="global",
                department_id=departments[0].id,
            ),
            UserRole(user_id=user.id, role_id=citizen.id, scope_type="global"),
            UserRole(
                user_id=user.id,
                role_id=officer.id,
                scope_type="department",
                department_id=departments[0].id,
            ),
        ]:
            session.add(assignment)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
        for email in ("Fictional@example.invalid", "fictional@example.invalid"):
            session.add(
                User(email=email, password_hash="fictional-hash-marker", display_name="Fictional")
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
        assert len(list(session.scalars(select(UserRole)))) == 3


def test_unique_codes_and_role_permission_constraints(database):
    engine, migrate = database
    migrate("upgrade", "head")
    with Session(engine) as session:
        role = session.scalar(select(Role).where(Role.code == "citizen"))
        permission = session.scalar(
            select(Permission).where(Permission.code == "grievance.read_own")
        )
        session.add(RolePermission(role_id=role.id, permission_id=permission.id))
        session.commit()
        for item in [
            Role(code="citizen", name="Duplicate", scope_type="global"),
            Role(code="invented", name="Invalid", scope_type="global"),
            Permission(code="grievance.read_own", description="Duplicate"),
            RolePermission(role_id=role.id, permission_id=permission.id),
            RolePermission(role_id=role.id, permission_id="missing"),
        ]:
            session.add(item)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
        session.add(
            AuditEvent(
                actor_id="fictional-actor",
                action="fixture",
                target_type="case",
                target_id="fixture",
                reason="fictional",
                correlation_id="fixture-id",
                outcome="allowed",
                reason_code="fixture",
                created_at=datetime.now(UTC),
            )
        )
        session.commit()
        event = session.scalar(select(AuditEvent))
        assert event.correlation_id == "fixture-id"
        assert (
            event.created_at is not None
            and event.outcome == "allowed"
            and event.reason_code == "fixture"
        )
