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

from app.core.logging import request_correlation_id
from app.core.policy import evaluate_privacy_policy
from app.db.session import create_db_engine
from app.models import AuditEvent, Category, Department, Grievance, Role, User, UserRole
from app.services.audit import AuditInput, append_audit
from app.services.privacy import invoke_provider, project_view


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
    assert len(list(session.scalars(select(AuditEvent)))) == 2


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
