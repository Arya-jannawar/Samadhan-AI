"""Demo precedent retrieval for unified HackFusion lab."""

from dataclasses import replace
from uuid import uuid4

import pytest
import test_authenticated_history as history_tests
from sqlalchemy.orm import sessionmaker
from test_authenticated_history import reviewed_case as reviewed_case

from app.core.errors import DomainError
from app.rag.demo_historical import DemoHistoricalBackend, demo_release_enabled
from app.rag.finalization import Decision, finalize


def test_demo_release_flag(monkeypatch):
    monkeypatch.delenv("SAMADHAN_RAG_DEMO_RELEASE", raising=False)
    monkeypatch.delenv("SAMADHAN_OFFICER_LAB", raising=False)
    assert demo_release_enabled() is False
    monkeypatch.setenv("SAMADHAN_RAG_DEMO_RELEASE", "approved")
    monkeypatch.setenv("SAMADHAN_DEMO_MODE", "unified")
    assert demo_release_enabled() is True


def test_finalize_demo_path(auth_context, monkeypatch):
    monkeypatch.setenv("SAMADHAN_RAG_DEMO_RELEASE", "approved")
    client, engine = auth_context
    sessions = sessionmaker(engine, expire_on_commit=False)
    backend = DemoHistoricalBackend()
    req = Decision(uuid4(), uuid4(), uuid4(), uuid4())
    with pytest.raises(DomainError):
        finalize(sessions, backend, req, 3, require_authorization_audit=False)


def test_unreviewed_records_cannot_supply_evidence(auth_context):
    from sqlalchemy.orm import Session

    from app.models import Category, Department, HistoricalGrievance
    from app.rag.demo_historical import _history_directory

    _, engine = auth_context
    with Session(engine) as db, db.begin():
        dep = Department(external_id="test", name="Fictional department")
        db.add(dep)
        db.flush()
        cat = Category(
            external_id="test",
            name="Water",
            responsible_department_id=dep.id,
            is_sensitive=False,
            is_identity_hiding=False,
        )
        db.add(cat)
        db.flush()
        for status in ("In Progress", "Resolved"):
            db.add(
                HistoricalGrievance(
                    external_id=status,
                    category_id=cat.id,
                    department_id=dep.id,
                    source_payload=dict(
                        status=status,
                        complaint_text="Fictional water issue",
                        sensitive="False",
                        identity_hiding="False",
                    ),
                )
            )
        db.flush()
        assert _history_directory(db, cat.id, dep.id) == ()


@pytest.fixture
def resolved_source(monkeypatch):
    original = history_tests.fictional_row

    def rows(name):
        row = original(name)
        if name == history_tests.HISTORY:
            row.update(
                complaint_text="Fictional test",
                status="Resolved",
                resolution_date="2024-03-01",
                resolution_actor="HUMAN_OFFICER",
                resolution_text="Fictional repair verified",
            )
        return row

    monkeypatch.setattr(history_tests, "fictional_row", rows)


def test_reviewed_demo_release_and_withdrawal(resolved_source, reviewed_case):
    c = reviewed_case
    _, request, _, attestation = history_tests.prepare_release(c)
    backend = DemoHistoricalBackend()
    result = finalize(c.sessions, backend, request, 1, require_authorization_audit=True)
    assert result.supporting_ids == (c.entry.historical_id,)
    withdrawal = c.intent("withdraw").model_copy(update={"attestation_id": attestation})
    c.service.decide(c.tokens[1], withdrawal, uuid4())
    after = finalize(c.sessions, backend, replace(request, id=uuid4()), 1)
    assert after.status == "insufficient_evidence"
    assert not after.supporting_ids


def test_unresolved_history_with_attestation_is_still_excluded(reviewed_case):
    c = reviewed_case
    _, request, _, _ = history_tests.prepare_release(c)
    result = finalize(c.sessions, DemoHistoricalBackend(), request, 1)
    assert result.status == "insufficient_evidence"
    assert not result.supporting_ids
