"""Demo precedent retrieval for unified HackFusion lab."""

from uuid import uuid4

import pytest
from sqlalchemy.orm import sessionmaker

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