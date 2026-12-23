"""Track A retrieval and HTTP tests using only fictional data and local adapters."""

from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session
from test_authorization import make_user

from app.api.v1 import rag as rag_api
from app.api.v1.auth import auth_settings
from app.core.errors import DomainError
from app.core.tokens import create_access_token
from app.models import (
    AuditEvent,
    Category,
    Department,
    Grievance,
    GrievanceDraft,
    HistoricalGrievance,
)
from app.rag.contracts import (
    ApprovedMetadata,
    EmbeddingModel,
    IndexedDocument,
    IndexSpec,
    SourceProvenance,
    VectorHit,
)
from app.rag.fictional_adapter import FictionalInMemoryIndex
from app.rag.retrieval import RetrievalBackend


@pytest.fixture(scope="module")
def rag_database(tmp_path_factory):
    from alembic.config import Config

    from alembic import command
    from app.core.config import settings
    from app.db.session import create_db_engine

    path = tmp_path_factory.mktemp("fictional-retrieval") / "rag.sqlite"
    url = f"sqlite:///{path.as_posix()}"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(settings, "database_url", url)
        command.upgrade(Config("alembic.ini"), "head")
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


def seed(db):
    departments = [
        Department(external_id=str(uuid4()), name="Fictional department", source_payload={})
        for _ in range(2)
    ]
    db.add_all(departments)
    db.flush()
    department, other = (row.id for row in departments)
    owner = make_user(db, ("citizen", None))
    officer = make_user(db, ("officer", department))
    admin = make_user(db, ("system_admin", None))
    other_officer = make_user(db, ("officer", other))
    category = Category(
        external_id=str(uuid4()),
        name="Fictional category",
        responsible_department_id=department,
        is_sensitive=False,
        is_identity_hiding=False,
        source_payload={},
    )
    draft = GrievanceDraft(
        owner_id=owner.id,
        complaint_text="Fictional confidential text",
        language="en",
        state="confirmed",
        confirmed_by_id=owner.id,
        confirmed_at=datetime.now(UTC),
    )
    db.add_all([category, draft])
    db.flush()
    grievance = Grievance(
        reference=str(uuid4()),
        owner_id=owner.id,
        source_draft_id=draft.id,
        category_id=category.id,
        department_id=department,
        complaint_text=draft.complaint_text,
        language="en",
        status="routed",
        sensitive_snapshot=False,
        identity_hiding_snapshot=False,
        human_review_required=False,
    )
    history = HistoricalGrievance(
        external_id=str(uuid4()),
        category_id=category.id,
        department_id=department,
        source_payload={"private": "fictional payload"},
    )
    db.add_all([grievance, history])
    db.commit()
    return SimpleNamespace(
        category=category,
        department=department,
        other=other,
        officer=officer,
        admin=admin,
        other_officer=other_officer,
        owner=owner,
        grievance=grievance,
        history=history,
    )


class FictionalEmbedder:
    model = EmbeddingModel(model_id="fixture", model_revision="1", dimensions=2)

    def embed(self, texts):
        assert texts == ("Approved fictional label",)
        return ((1.0, 0.0),)


def build_case(db):
    data = seed(db)
    spec = IndexSpec(
        index_version="fixture-index",
        model=FictionalEmbedder.model,
        dataset="fictional_fixture",
        dataset_version="fixture-batch",
        policy_version="fixture-policy",
    )
    provenance = SourceProvenance(
        dataset=spec.dataset,
        dataset_version=spec.dataset_version,
        policy_version=spec.policy_version,
        document_revision=uuid4(),
    )
    entry = IndexedDocument(
        historical_id=UUID(data.history.id),
        metadata=ApprovedMetadata(
            category_id=UUID(data.category.id), department_id=UUID(data.department)
        ),
        provenance=provenance,
        embedding=(1.0, 0.0),
    )
    index = FictionalInMemoryIndex()
    index.create(spec)
    index.upsert(spec, (entry,))
    approvals = {entry.historical_id: provenance}
    backend = RetrievalBackend(
        spec,
        FictionalEmbedder(),
        index,
        lambda _db, key: approvals.get(key),
        lambda _db, key: "Approved fictional label" if key == entry.metadata.category_id else None,
    )
    data.db, data.entry, data.backend, data.approvals = db, entry, backend, approvals
    return data


@pytest.fixture
def case(rag_database):
    with Session(rag_database, expire_on_commit=False) as db:
        yield build_case(db)


def retrieve(case, top_k=1):
    return case.backend.retrieve(
        case.db, case.officer.id, UUID(case.grievance.id), top_k, fictional_test=True
    )


def test_verified_fictional_evidence_and_no_network_or_mutation(case, monkeypatch):
    import socket

    def unexpected_connect(*_args, **_kwargs):
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(socket.socket, "connect", unexpected_connect)
    result = retrieve(case)
    assert result.status == "ok"
    (evidence,) = result.evidence
    assert evidence.historical_id == case.entry.historical_id
    assert evidence.provenance == case.entry.provenance
    assert evidence.index_version == case.backend.spec.index_version
    assert set(evidence.model_dump()) == {
        "historical_id",
        "metadata",
        "provenance",
        "index_version",
        "verification_source",
    }
    assert case.grievance.status == "routed" and case.grievance.version == 1
    blocked = case.backend.retrieve(case.db, case.officer.id, UUID(case.grievance.id), 1)
    assert blocked.error == "incompatible_index"


@pytest.mark.parametrize("actor", ["admin", "owner", "other_officer"])
def test_staff_scope_denies_other_roles(case, actor):
    with pytest.raises(DomainError) as error:
        case.backend.retrieve(
            case.db, getattr(case, actor).id, UUID(case.grievance.id), 1, fictional_test=True
        )
    assert error.value.status_code == 404


@pytest.mark.parametrize("limit", [0, 51, True])
def test_top_k_bounds(case, limit):
    with pytest.raises(DomainError) as error:
        retrieve(case, limit)
    assert error.value.status_code == 422


@pytest.mark.parametrize(
    "condition", ["missing", "stale", "approval_absent", "sql_department", "sql_category"]
)
def test_sql_scope_and_approval_reject_unverifiable_evidence(case, condition):
    if condition == "missing":
        case.db.delete(case.history)
    elif condition == "sql_department":
        case.history.department_id = case.other
    elif condition == "sql_category":
        other = Category(
            external_id=str(uuid4()),
            name="Fictional other category",
            responsible_department_id=case.department,
            source_payload={},
        )
        case.db.add(other)
        case.db.flush()
        case.history.category_id = other.id
    elif condition == "approval_absent":
        case.approvals.clear()
    else:
        case.approvals[case.entry.historical_id] = case.entry.provenance.model_copy(
            update={"document_revision": uuid4()}
        )
    case.db.flush()
    result = retrieve(case)
    assert result.status == "no_evidence" and not result.evidence


@pytest.mark.parametrize("reason", ["sensitive", "unknown", "review", "legacy", "unrouted"])
def test_restricted_and_unknown_grievances_fail_closed(case, reason):
    if reason == "sensitive":
        case.category.is_sensitive = True
    elif reason == "unknown":
        case.category.is_identity_hiding = None
    elif reason == "review":
        case.grievance.human_review_required = True
    elif reason == "unrouted":
        case.grievance.human_review_required = True
        case.grievance.department_id = None
    else:
        case.grievance.source_draft_id = None
    case.db.flush()
    with pytest.raises(DomainError):
        retrieve(case)


def hit_for(case):
    return VectorHit(
        historical_id=case.entry.historical_id,
        metadata=case.entry.metadata,
        provenance=case.entry.provenance,
        similarity=1.0,
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("similarity", float("nan")),
        ("similarity", 2.0),
        ("historical_id", "bad"),
        ("metadata", {"address": "fictional"}),
        ("provenance", {"unknown": "fictional"}),
    ],
)
def test_invalid_vector_hits_rejected(case, monkeypatch, field, value):
    bad = hit_for(case).model_copy(update={field: value})
    monkeypatch.setattr(case.backend.index, "search", lambda *_: (bad,))
    assert retrieve(case).error == "invalid_adapter_output"


def test_result_limit_and_empty_or_unavailable_index(case, monkeypatch):
    hit = hit_for(case)
    with monkeypatch.context() as patch:
        patch.setattr(case.backend.index, "search", lambda *_: (hit, hit))
        assert retrieve(case).error == "invalid_adapter_output"
    empty = FictionalInMemoryIndex()
    case.backend = replace(case.backend, index=empty)
    assert retrieve(case).error == "not_ready"
    empty.create(case.backend.spec)
    assert retrieve(case).status == "no_evidence"

    def fail(*_):
        raise RuntimeError("private adapter details")

    monkeypatch.setattr(empty, "search", fail)
    result = retrieve(case)
    assert result.error == "adapter_unavailable"
    assert "private" not in result.model_dump_json()


def test_current_policy_rechecked_after_search(case, monkeypatch):
    search = case.backend.index.search

    def change_policy(*args):
        hits = search(*args)
        case.category.is_sensitive = True
        case.db.flush()
        return hits

    monkeypatch.setattr(case.backend.index, "search", change_policy)
    with pytest.raises(DomainError):
        retrieve(case)


def test_route_scope_cache_audit_and_audit_failure(auth_context, monkeypatch):
    client, engine = auth_context
    client.app.include_router(rag_api.router, prefix="/api/v1")
    config = client.app.dependency_overrides[auth_settings]()
    with Session(engine, expire_on_commit=False) as db:
        data = build_case(db)
        allowed = {"Authorization": f"Bearer {create_access_token(data.officer.id, config)}"}
        denied = {"Authorization": f"Bearer {create_access_token(data.admin.id, config)}"}
        path = f"/api/v1/grievances/{data.grievance.id}/recommendations"

    assert client.post(path, json={}).status_code == 401
    assert (
        client.post(path, json={"department_id": data.department}, headers=allowed).status_code
        == 422
    )
    assert client.post(path, json={}, headers=denied).status_code == 404
    response = client.post(path, json={}, headers=allowed)
    assert response.status_code == 503 and response.json()["error"] == "not_ready"
    assert response.headers["cache-control"] == "no-store"
    with Session(engine) as db:
        events = list(db.scalars(select(AuditEvent).order_by(AuditEvent.created_at)))
        assert [
            (event.outcome, event.reason_code)
            for event in events
            if event.action == "rag.recommendation"
        ] == [("denied", "resource_unavailable"), ("unavailable", "domain_not_ready")]
        assert [
            (event.outcome, event.target_id)
            for event in events
            if event.action == "authorization.check"
        ] == [
            ("denied", "unresolved"),
            ("allowed", data.grievance.id),
        ]
        assert db.get(Grievance, data.grievance.id).status == "routed"

    class TestOnlyRetrieval(RetrievalBackend):
        def retrieve(self, session, actor_id, grievance_id, top_k):
            return super().retrieve(session, actor_id, grievance_id, top_k, fictional_test=True)

    backend = TestOnlyRetrieval(
        data.backend.spec,
        data.backend.embedder,
        data.backend.index,
        data.backend.approval,
        data.backend.query_label,
    )
    client.app.dependency_overrides[rag_api.recommendation_services] = lambda: (
        rag_api.RecommendationServices(backend)
    )
    response = client.post(path, json={}, headers=allowed)
    assert response.status_code == 200 and response.json()["status"] == "insufficient_evidence"
    client.app.dependency_overrides[rag_api.recommendation_services] = lambda: (
        rag_api.RecommendationServices(backend, lambda *_: True)
    )
    response = client.post(path, json={}, headers=allowed)
    assert response.status_code == 200 and response.json()["status"] == "advisory"
    assert response.json()["supporting_ids"] == [str(data.entry.historical_id)]
    assert response.headers["cache-control"] == "no-store"
    assert "confidential" not in response.text and "embedding" not in response.json()

    def fail_audit(*_):
        raise RuntimeError("Private audit error")

    with monkeypatch.context() as patch:
        patch.setattr(rag_api, "append_audit", fail_audit)
        response = client.post(path, json={}, headers=allowed)
    assert response.status_code == 500 and "Private audit error" not in response.text
    assert "supporting_ids" not in response.json()

    with Session(engine) as db:
        audit_count = db.scalar(select(func.count()).select_from(AuditEvent))
        version = db.get(Grievance, data.grievance.id).version

    def fail_flush(*_):
        raise RuntimeError("Private flush failure")

    event.listen(Session, "before_flush", fail_flush)
    try:
        response = client.post(path, json={}, headers=allowed)
    finally:
        event.remove(Session, "before_flush", fail_flush)
    assert response.status_code == 500 and "supporting_ids" not in response.json()
    assert "Private flush failure" not in response.text

    def fail_commit(_session):
        raise RuntimeError("Private audit commit error")

    event.listen(Session, "before_commit", fail_commit)
    try:
        response = client.post(path, json={}, headers=allowed)
    finally:
        event.remove(Session, "before_commit", fail_commit)
    assert response.status_code == 500 and "Private audit commit error" not in response.text
    assert "supporting_ids" not in response.json()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(AuditEvent)) == audit_count
        grievance = db.get(Grievance, data.grievance.id)
        assert (grievance.status, grievance.version) == ("routed", version)

    # A post-commit acknowledgement failure must not release or repeat the result.
    event.listen(Session, "after_commit", fail_commit)
    try:
        response = client.post(path, json={}, headers=allowed)
    finally:
        event.remove(Session, "after_commit", fail_commit)
    assert response.status_code == 500 and "supporting_ids" not in response.json()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(AuditEvent)) == audit_count + 2
        grievance = db.get(Grievance, data.grievance.id)
        assert (grievance.status, grievance.version) == ("routed", version)
