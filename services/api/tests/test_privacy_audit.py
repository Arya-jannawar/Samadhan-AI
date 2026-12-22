"""Fictional privacy and audit cases using isolated migrated SQLite databases."""

import itertools
import os
import shutil
import subprocess
import sys
from datetime import UTC
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.core.logging import request_correlation_id
from app.core.policy import evaluate_privacy_policy
from app.db.session import create_db_engine
from app.models import AuditEvent, Category, Department, Grievance, Role, User, UserRole
from app.services.audit import AuditInput, append_audit
from app.services.privacy import invoke_provider, project_view
from app.services.protected_mutation import execute_protected_mutation


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    path = tmp_path_factory.mktemp("fictional_privacy") / "template.sqlite"
    env = os.environ.copy()
    env.update(
        {"SAMADHAN_DATABASE_URL": f"sqlite:///{path.as_posix()}", "SAMADHAN_AUTH_ENABLED": "false"}
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[3],
        env=env,
        check=True,
        capture_output=True,
    )
    return path


@pytest.fixture
def database(template, tmp_path):
    path = tmp_path / "fictional.sqlite"
    shutil.copyfile(template, path)
    engine = create_db_engine(f"sqlite:///{path.as_posix()}")
    with Session(engine, expire_on_commit=False) as session:
        yield session, engine
    engine.dispose()


def fixture_actor(session, sensitive=False, hidden=False, role="officer"):
    department = Department(external_id="fictional-department", name="Fictional", source_payload={})
    user = User(
        email="fictional@example.com", password_hash="fictional-hash", display_name="Fictional"
    )
    session.add_all([department, user])
    session.flush()
    category = Category(
        external_id="fictional-category",
        name="Fictional",
        department=department,
        is_sensitive=sensitive,
        is_identity_hiding=hidden,
        source_payload={},
    )
    session.add(category)
    user_role = session.scalar(select(Role).where(Role.code == role))
    session.add_all(
        [
            UserRole(
                user_id=user.id,
                role_id=user_role.id,
                scope_type=user_role.scope_type,
                department_id=department.id if user_role.scope_type == "department" else None,
            ),
        ]
    )
    session.commit()
    return user.id, category.id


@pytest.mark.parametrize("sensitive,hidden", list(itertools.product([False, True, None], repeat=2)))
def test_database_policy_matrix_and_provider_boundary(database, sensitive, hidden):
    session, _ = database
    actor, category = fixture_actor(session, sensitive, hidden)
    called = []
    decision = invoke_provider(
        session,
        actor_id=actor,
        category_id=category,
        payload={},
        provider=lambda data: called.append(data),
    )
    permitted = sensitive is False and hidden is False
    assert decision.allowed is permitted
    assert decision.privacy.human_review_required is not permitted
    assert not decision.privacy.autonomous_resolution_allowed
    assert not decision.privacy.identity_disclosure_allowed
    assert not decision.privacy.autonomous_rejection_allowed
    assert not decision.privacy.automated_legal_liability_allowed
    assert called == (
        [{"schema_version": 1, "data_type": "category_policy", "policy_class": "non_sensitive"}]
        if permitted
        else []
    )
    assert len(list(session.scalars(select(AuditEvent)))) == (4 if permitted else 2)


@pytest.mark.parametrize("value", [0, 1, "false", [], {}])
def test_malformed_policy_function_fails_closed(value):
    result = evaluate_privacy_policy(is_sensitive=value, is_identity_hiding=False)
    assert not result.external_processing_allowed and result.human_review_required


def test_missing_malformed_and_untrusted_payload_fail_closed(database):
    session, _ = database
    actor, category = fixture_actor(session)
    called = []
    for category_id, payload in [
        ("bad-id", {}),
        (str(uuid4()), {}),
        (category, {"sensitive": False}),
        (category, {"text": "fictional private complaint"}),
        (category, object()),
    ]:
        result = invoke_provider(
            session,
            actor_id=actor,
            category_id=category_id,
            payload=payload,
            provider=lambda value: called.append(value),
        )
        assert not result.allowed
    with session.begin():
        session.execute(
            text("UPDATE categories SET is_sensitive = 2 WHERE id = :id"), {"id": category}
        )
    result = invoke_provider(
        session,
        actor_id=actor,
        category_id=category,
        payload={},
        provider=lambda value: called.append(value),
    )
    assert not result.allowed and result.privacy.human_review_required and not called


def test_unauthorized_actor_and_system_admin_cannot_disclose_identity(database):
    session, _ = database
    actor, category = fixture_actor(session, hidden=True, role="system_admin")
    calls = []
    result = invoke_provider(
        session, actor_id=actor, category_id=category, payload={}, provider=calls.append
    )
    assert not result.allowed and not calls
    private = {
        "status": "registered",
        "name": "fictional",
        "email": "fictional@example.com",
        "address": "fictional exact location",
        "source_payload": {"identity": "fictional"},
        "nested": {"token": "fictional"},
    }
    for audience in ("public", "provider", "staff", "citizen"):
        view = project_view(private, audience, authorized=True, actor_id=actor, owner_id=actor)
        assert view == {"status": "registered"}
        assert "fictional" not in str(view)
    with pytest.raises(PermissionError):
        project_view(private, "staff")
    with pytest.raises(PermissionError):
        project_view(private, "citizen", authorized=True, actor_id=actor, owner_id=str(uuid4()))


def test_unauthorized_actor_is_denied_for_nonsensitive_category(database):
    session, _ = database
    actor, category = fixture_actor(session, role="citizen")
    called = []
    result = invoke_provider(
        session, actor_id=actor, category_id=category, payload={}, provider=called.append
    )
    assert not result.allowed and result.reason == "permission_denied" and not called
    records = list(session.scalars(select(AuditEvent)))
    assert len(records) == 2 and all(item.outcome == "denied" for item in records)


def test_audit_rejects_transaction_free_session(database):
    session, _ = database
    with pytest.raises(RuntimeError, match="active transaction"):
        append_audit(session, sample_event())
    assert session.scalar(select(AuditEvent)) is None


def sample_event(**changes):
    data = {
        "actor_type": "HUMAN",
        "actor_id": str(uuid4()),
        "action": "protected.mutation",
        "target_type": "grievance",
        "target_id": str(uuid4()),
        "outcome": "succeeded",
        "reason_code": "mutation_completed",
    }
    data.update(changes)
    return AuditInput(**data)


def test_audit_persistence_correlation_and_legacy_rows(database):
    session, _ = database
    correlation = str(uuid4())
    token = request_correlation_id.set(correlation)
    try:
        with session.begin():
            session.add(
                AuditEvent(
                    id=str(uuid4()),
                    action="legacy",
                    target_type="case",
                    target_id="legacy",
                    reason="legacy",
                )
            )
            item = append_audit(session, sample_event())
            assert item.created_at.utcoffset() == UTC.utcoffset(item.created_at)
    finally:
        request_correlation_id.reset(token)
    entries = list(session.scalars(select(AuditEvent)))
    assert len(entries) == 2 and any(e.action == "legacy" and e.actor_type is None for e in entries)
    stored = next(e for e in entries if e.action == "protected.mutation")
    assert stored.correlation_id == correlation and stored.reason == "structured_policy_event"
    assert stored.model_id is None and stored.confidence is None


@pytest.mark.parametrize(
    "changes",
    [
        {"actor_id": "fictional@example.com"},
        {"actor_type": "AI_SYSTEM", "model_id": "fake", "confidence": 0.5},
        {"model_id": "fake"},
        {"confidence": -1},
        {"action": "private complaint"},
        {"outcome": "denied"},
        {"reason_code": "private text"},
        {"action": []},
        {"target_id": "fictional-address"},
        {"correlation_id": "secret@example.com"},
    ],
)
def test_invalid_audit_input_rejected_without_persistence(database, changes):
    session, _ = database
    with pytest.raises(ValueError):
        with session.begin():
            append_audit(session, sample_event(**changes))
    assert session.scalar(select(AuditEvent)) is None


def test_mutation_audit_atomicity_and_failure(database):
    session, _ = database
    with session.begin():
        session.add(Grievance(reference="FIXTURE-1", status="registered"))
        append_audit(session, sample_event())
    with pytest.raises(RuntimeError):
        with session.begin():
            session.add(Grievance(reference="FIXTURE-ROLLBACK", status="registered"))
            append_audit(session, sample_event())
            raise RuntimeError("fictional rollback")

    def fail_insert(*_):
        raise RuntimeError("fictional audit failure")

    event.listen(AuditEvent, "before_insert", fail_insert)
    try:
        with pytest.raises(RuntimeError):
            with session.begin():
                session.add(Grievance(reference="FIXTURE-AUDIT-FAIL", status="registered"))
                append_audit(session, sample_event())
    finally:
        event.remove(AuditEvent, "before_insert", fail_insert)
    assert len(list(session.scalars(select(Grievance)))) == 1
    assert len(list(session.scalars(select(AuditEvent)))) == 1


def test_denial_audit_survives_separate_mutation_rollback(database):
    session, _ = database
    actor, category = fixture_actor(session, sensitive=True)
    called = []
    assert not invoke_provider(
        session, actor_id=actor, category_id=category, payload={}, provider=called.append
    ).allowed
    with pytest.raises(RuntimeError):
        with session.begin():
            session.add(Grievance(reference="FIXTURE-ROLLBACK", status="registered"))
            raise RuntimeError("fictional failure")
    entries = list(session.scalars(select(AuditEvent)))
    assert len(entries) == 2 and any(
        e.action == "privacy.provider_access" and e.outcome == "denied" for e in entries
    )
    assert not called and session.scalar(select(Grievance)) is None


def test_provider_is_not_called_when_required_audit_fails(database):
    session, _ = database
    actor, category = fixture_actor(session)
    called = []

    def fail_insert(*_):
        raise RuntimeError("fictional audit failure")

    event.listen(AuditEvent, "before_insert", fail_insert)
    try:
        with pytest.raises(RuntimeError):
            invoke_provider(
                session, actor_id=actor, category_id=category, payload={}, provider=called.append
            )
    finally:
        event.remove(AuditEvent, "before_insert", fail_insert)
    assert not called and session.scalar(select(AuditEvent)) is None


@pytest.mark.parametrize(
    "result,expected",
    [
        ({"acknowledged": True}, "succeeded"),
        ({"acknowledged": True, "unexpected": "private"}, "invalid_output"),
        ("raw fictional response", "invalid_output"),
        (None, "invalid_output"),
    ],
)
def test_provider_output_is_strictly_validated(database, result, expected):
    session, _ = database
    actor, category = fixture_actor(session)
    decision = invoke_provider(
        session, actor_id=actor, category_id=category, payload={}, provider=lambda _: result
    )
    assert decision.allowed and decision.execution_status == expected
    assert (decision.provider_result is not None) is (expected == "succeeded")


def test_provider_exception_is_safe_and_not_logged_as_success(database):
    session, _ = database
    actor, category = fixture_actor(session)

    def fail(_):
        raise RuntimeError("fictional secret raw provider response")

    result = invoke_provider(
        session, actor_id=actor, category_id=category, payload={}, provider=fail
    )
    assert result.allowed and result.execution_status == "failed" and result.provider_result is None
    assert "fictional secret" not in repr(result)


@pytest.mark.parametrize("change", ["policy", "permission"])
def test_provider_revalidates_after_initial_audit_commit(database, change):
    session, engine = database
    actor, category = fixture_actor(session)
    called = []
    changed = []

    def after_commit(_):
        if changed:
            return
        changed.append(True)
        with engine.begin() as connection:
            if change == "policy":
                connection.execute(
                    text("UPDATE categories SET is_sensitive = 1 WHERE id = :id"), {"id": category}
                )
            else:
                connection.execute(
                    text("DELETE FROM user_roles WHERE user_id = :id"), {"id": actor}
                )

    event.listen(session, "after_commit", after_commit)
    try:
        result = invoke_provider(
            session, actor_id=actor, category_id=category, payload={}, provider=called.append
        )
    finally:
        event.remove(session, "after_commit", after_commit)
    assert not result.allowed and not called
    records = list(session.scalars(select(AuditEvent)))
    assert len(records) == 4 and records[-1].outcome == "denied"


@pytest.mark.parametrize(
    "failure",
    [
        None,
        "mutation",
        "audit_validation",
        "audit_database",
        "callback_commit",
        "resource",
        "permission",
    ],
)
def test_protected_mutation_transaction_ownership(database, monkeypatch, failure):
    from types import SimpleNamespace

    import app.services.protected_mutation as module

    session, _ = database
    actor, category = fixture_actor(session)
    department_id = session.scalar(
        select(Category.responsible_department_id).where(Category.id == category)
    )
    session.rollback()
    target = Grievance(reference="FICTIONAL-TARGET", status="registered")
    session.add(target)
    session.commit()

    def load(value):
        stored = value.scalar(select(Grievance).where(Grievance.reference == "FICTIONAL-TARGET"))
        return SimpleNamespace(id=stored.id, department_id=department_id, stored=stored)

    def mutate(value, resource):
        resource.stored.status = "resolved"
        if failure == "mutation":
            raise RuntimeError("fictional mutation failure")
        if failure == "callback_commit":
            value.commit()
        return "done"

    if failure == "audit_validation":

        def bad_audit(*_):
            raise ValueError("fictional audit validation failure")

        monkeypatch.setattr(module, "append_audit", bad_audit)
    if failure == "audit_database":

        def fail_insert(*_):
            raise RuntimeError("fictional audit database failure")

        event.listen(AuditEvent, "before_insert", fail_insert)
    try:
        kwargs = dict(
            actor_id=actor,
            permission="grievance.update_department" if failure != "permission" else "audit.read",
            load_resource=load,
            check_resource=lambda *_: failure != "resource",
            mutate=mutate,
        )
        if failure is None:
            assert execute_protected_mutation(session, **kwargs) == "done"
        else:
            with pytest.raises((DomainError, RuntimeError, ValueError)):
                execute_protected_mutation(session, **kwargs)
    finally:
        if failure == "audit_database":
            event.remove(AuditEvent, "before_insert", fail_insert)
    stored = session.scalar(select(Grievance).where(Grievance.reference == "FICTIONAL-TARGET"))
    assert stored.status == ("resolved" if failure is None else "registered")
    entries = list(session.scalars(select(AuditEvent)))
    assert len(entries) == (1 if failure in (None, "permission", "resource") else 0)
    if failure in ("permission", "resource"):
        assert entries[0].outcome == "denied" and entries[0].reason_code == "permission_denied"


def test_protected_mutation_does_not_touch_caller_transaction(database):
    session, _ = database
    actor, _ = fixture_actor(session)
    with session.begin():
        session.add(Grievance(reference="CALLER-OWNED", status="registered"))
        with pytest.raises(DomainError, match="transaction-free"):
            execute_protected_mutation(
                session,
                actor_id=actor,
                permission="audit.read",
                load_resource=lambda _: None,
                check_resource=lambda *_: True,
                mutate=lambda *_: None,
            )
    assert (
        session.scalar(select(Grievance).where(Grievance.reference == "CALLER-OWNED")) is not None
    )


def test_concurrent_request_correlation_matches_auth_authorization_and_audit(database):
    import base64
    import json
    import logging
    from concurrent.futures import ThreadPoolExecutor
    from typing import Annotated

    from fastapi import Depends
    from fastapi.testclient import TestClient

    from app.api.v1.auth import auth_settings, current_user
    from app.core.config import Settings
    from app.core.logging import JsonFormatter
    from app.core.tokens import create_access_token
    from app.db.session import get_db
    from app.main import create_app
    from app.services.auth import event as auth_event

    session, engine = database
    actor, category = fixture_actor(session)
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

    @app.get("/fictional/correlation")
    def endpoint(user: Annotated[User, Depends(current_user)]):
        # Test-only event confirms the same context reaches auth, authz and audit.
        auth_event("login_success")
        with Session(engine) as isolated:
            result = invoke_provider(
                isolated,
                actor_id=user.id,
                category_id=category,
                payload={},
                provider=lambda _: {"acknowledged": True},
            )
        return {"status": result.execution_status}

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
            token = create_access_token(actor, config)

            def request(index):
                result = client.get(
                    "/fictional/correlation",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "X-Correlation-ID": f"untrusted-{index}",
                    },
                )
                assert result.status_code == 200 and result.json()["status"] == "succeeded"
                return result.headers["X-Correlation-ID"]

            with ThreadPoolExecutor(max_workers=3) as pool:
                ids = list(pool.map(request, range(3)))
    finally:
        logger.removeHandler(handler)
    assert len(set(ids)) == 3
    events = list(session.scalars(select(AuditEvent)))
    assert len(events) == 12 and {entry.correlation_id for entry in events} == set(ids)
    for identifier in ids:
        assert any(
            item["event"] == "login_success" and item["correlation_id"] == identifier
            for item in output
        )
        assert any(
            item["event"] == "authorization_allowed" and item["correlation_id"] == identifier
            for item in output
        )
    assert token not in json.dumps(output)
