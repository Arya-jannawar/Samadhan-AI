"""HTTP release tests using a separate app, fictional SQLite records and a local encoder."""

import json
from dataclasses import replace
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session
from test_rag_finalization import case as case

from app.api.v1 import rag as rag_api
from app.api.v1.auth import auth_settings
from app.core.tokens import create_access_token
from app.models import (
    ActorAuthorizationVersion,
    AuditEvent,
    Category,
    Grievance,
    GrievanceDraft,
    GrievanceStatusEvent,
    HistoricalApprovalRevision,
    ReceiptEvidence,
    ReleaseDomain,
    ReleaseGeneration,
    ReleaseReceipt,
    ResolutionAttestation,
    User,
)
from app.rag import finalization as flow
from app.rag import release


@pytest.fixture
def endpoint(case, auth_context):
    client, _ = auth_context
    client.app.include_router(rag_api.router, prefix="/api/v1")
    client.app.dependency_overrides[rag_api.recommendation_services] = lambda: case.backend
    client.app.dependency_overrides[rag_api.primary_sessions] = lambda: case.sessions
    config = client.app.dependency_overrides[auth_settings]()

    def post(actor=None, *, gid=None, payload=None, headers=None):
        token = create_access_token(actor or case.data.officer.id, config)
        return client.post(
            f"/api/v1/grievances/{gid or case.data.grievance.id}/recommendations",
            json={} if payload is None else payload,
            headers={"Authorization": f"Bearer {token}", **(headers or {})},
        )

    return post


def test_route_scope_cache_audit_and_audit_failure(auth_context, case, monkeypatch):
    client, engine = auth_context
    client.app.include_router(rag_api.router, prefix="/api/v1")
    config = client.app.dependency_overrides[auth_settings]()
    with Session(engine, expire_on_commit=False) as db:
        data = case.data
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

    revoked = case.bound.model_copy(update={"status": "revoked"})
    client.app.dependency_overrides[rag_api.recommendation_services] = lambda: replace(
        case.backend, query_projection=lambda _: revoked
    )
    response = client.post(path, json={}, headers=allowed)
    assert response.status_code == 200 and response.json()["status"] == "insufficient_evidence"
    client.app.dependency_overrides[rag_api.recommendation_services] = lambda: case.backend
    response = client.post(path, json={}, headers=allowed)
    assert response.status_code == 200 and response.json()["status"] == "advisory"
    assert response.json()["supporting_ids"] == list(map(str, case.ids))
    assert response.headers["cache-control"] == "no-store"
    assert "confidential" not in response.text and "embedding" not in response.json()

    def fail_audit(*_):
        raise RuntimeError("Private audit error")

    with monkeypatch.context() as patch:
        patch.setattr(release, "append_audit", fail_audit)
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


def test_advisory_committed_order_correlation_and_unchanged_lifecycle(case, endpoint):
    def lifecycle(db):
        return tuple(
            tuple(db.execute(select(*model.__table__.columns)))
            for model in (Grievance, GrievanceDraft, GrievanceStatusEvent, Category)
        )

    with case.sessions() as db:
        before = lifecycle(db)
    response = endpoint(headers={"X-Correlation-ID": "untrusted"})
    assert response.status_code == 200
    correlation = UUID(response.headers["X-Correlation-ID"])
    assert (
        response.headers["Cache-Control"] == "no-store" and response.headers["Pragma"] == "no-cache"
    )
    body = response.json()
    assert set(body) == {
        "status",
        "supporting_ids",
        "suggestion",
        "evidence_summary",
        "human_review_required",
        "provenance",
        "limitations",
        "error",
    }
    assert (
        body["supporting_ids"] == list(map(str, case.ids)) and body["human_review_required"] is True
    )
    assert case.encoded == ["query: " + case.bound.sanitized_text]
    with case.sessions() as db:
        receipt = db.scalars(select(ReleaseReceipt)).one()
        audit = db.get(AuditEvent, receipt.audit_event_id)
        assert audit.correlation_id == str(correlation) and audit.actor_id == str(
            case.request.actor
        )
        assert receipt.generation_id == str(case.generation.id) and receipt.outcome == "advisory"
        evidence = db.scalars(
            select(ReceiptEvidence)
            .where(ReceiptEvidence.decision_id == receipt.decision_id)
            .order_by(ReceiptEvidence.position)
        ).all()
        assert [item.historical_id for item in evidence] == body["supporting_ids"]
        assert lifecycle(db) == before
    second = endpoint(payload={"top_k": 1})
    assert second.status_code == 200 and len(second.json()["supporting_ids"]) == 1
    assert second.headers["X-Correlation-ID"] != str(correlation)
    with case.sessions() as db:
        assert db.scalar(select(func.count()).select_from(ReleaseReceipt)) == 2


def test_invalid_requests_and_identity_overrides(case, endpoint):
    for field in (
        "actor_id",
        "department_id",
        "sensitive",
        "approval_status",
        "resolution_verified",
        "artifact_sha256",
        "dataset",
        "domain_enabled",
        "generation_id",
        "model",
        "path",
        "complaint_text",
        "decision_id",
        "correlation_id",
    ):
        response = endpoint(payload={field: "fictional-private-input"})
        assert response.status_code == 422 and "fictional-private-input" not in response.text
        assert response.headers["cache-control"] == "no-store"
    for count in (True, "2", 0, 51, 1.5):
        assert endpoint(payload={"top_k": count}).status_code == 422
    assert endpoint(gid="bad-uuid").status_code == 422
    assert endpoint(headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert not case.encoded
    with case.sessions() as db:
        assert not db.scalars(select(ReleaseReceipt)).all()


def test_inaccessible_grievances_are_indistinguishable(case, endpoint):
    denied = [
        endpoint(case.data.other_officer.id),
        endpoint(case.data.admin.id),
        endpoint(gid=uuid4()),
    ]
    with case.sessions.begin() as db:
        db.get(Category, case.data.category.id).is_identity_hiding = True
    denied.append(endpoint())
    with case.sessions.begin() as db:
        db.get(Category, case.data.category.id).is_identity_hiding = False
        db.get(Category, case.data.category.id).is_sensitive = True
    denied.append(endpoint())
    with case.sessions.begin() as db:
        db.get(Category, case.data.category.id).is_sensitive = False
        draft = db.get(GrievanceDraft, case.data.grievance.source_draft_id)
        draft.owner_id = draft.confirmed_by_id = case.data.admin.id
    denied.append(endpoint())
    first = None
    for response in denied:
        assert response.status_code == 404 and response.headers["cache-control"] == "no-store"
        body = response.json()
        assert body.pop("correlation_id") == response.headers["X-Correlation-ID"]
        first = first or body
        assert body == first
    with case.sessions.begin() as db:
        db.get(User, case.data.officer.id).is_active = False
    assert endpoint().status_code == 401 and not case.encoded
    with case.sessions() as db:
        receipts = db.scalars(select(ReleaseReceipt)).all()
        assert len(receipts) == len(denied) and all(
            r.outcome == "denied" and r.grievance_id is None for r in receipts
        )


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("disabled", "unavailable"),
        ("missing_generation", "unavailable"),
        ("incompatible", "unavailable"),
        ("corrupt", "unavailable"),
        ("forged_pointer", "unavailable"),
        ("embedding", "unavailable"),
        ("projection", "insufficient_evidence"),
        ("approval", "insufficient_evidence"),
        ("attestation", "insufficient_evidence"),
    ],
)
def test_secure_pipeline_failures(case, endpoint, fault, expected):
    if fault == "disabled":
        with case.sessions.begin() as db:
            domain = db.get(ReleaseDomain, str(case.bound.domain_id))
            domain.status = "disabled"
            domain.epoch += 1
    elif fault == "missing_generation":
        with case.sessions.begin() as db:
            db.get(ReleaseGeneration, str(case.generation.id)).active_slot = None
    elif fault in ("corrupt", "forged_pointer", "incompatible"):
        root = case.backend.store.root
        pointer = root / "active.json"
        data = json.loads(pointer.read_bytes())
        if fault == "incompatible":
            data["spec"]["model"]["model_revision"] = "fictional-other"
        else:
            image = root / case.generation.id.hex / "vectors.sqlite"
            image.write_bytes(b"fictional changed image")
            if fault == "forged_pointer":
                data["artifact_sha256"] = sha256(image.read_bytes()).hexdigest()
        pointer.write_text(json.dumps(data))
    elif fault == "embedding":

        def fail(_):
            raise ValueError("private encoder failure")

        from app.rag.embeddings import E5Embedder

        case.backend = replace(case.backend, embedder=E5Embedder(fail))
    elif fault == "projection":
        case.backend = replace(
            case.backend,
            query_projection=lambda _: case.bound.model_copy(update={"status": "revoked"}),
        )
    else:
        model = HistoricalApprovalRevision if fault == "approval" else ResolutionAttestation
        with case.sessions.begin() as db:
            for row in db.scalars(select(model)):
                row.status, row.active_slot = "revoked", None
    response = endpoint()
    assert response.status_code == (200 if expected == "insufficient_evidence" else 503)
    assert response.json()["status"] == expected and response.json()["supporting_ids"] == []
    assert "private" not in response.text
    if fault in (
        "disabled",
        "missing_generation",
        "incompatible",
        "corrupt",
        "forged_pointer",
        "projection",
    ):
        assert not case.encoded
    with case.sessions() as db:
        assert db.scalars(select(ReleaseReceipt.outcome)).one() == expected
        assert not db.scalars(select(ReceiptEvidence)).all()


@pytest.mark.parametrize("exhaust", [False, True])
def test_reprepare_or_withhold_at_retry_limit(case, endpoint, monkeypatch, exhaust):
    original = flow._locked_outcome
    attempts = []

    def intervene(db, request, prepared):
        if isinstance(prepared, flow.Prepared):
            attempts.append(prepared.candidate.actor_version)
            if len(attempts) == 1 or exhaust:
                with case.sessions.begin() as writer:
                    writer.get(ActorAuthorizationVersion, str(request.actor)).version += 1
        return original(db, request, prepared)

    monkeypatch.setattr(flow, "_locked_outcome", intervene)
    response = endpoint()
    assert attempts == [1, 2]
    assert response.status_code == (503 if exhaust else 200)
    assert response.json()["supporting_ids"] == ([] if exhaust else list(map(str, case.ids)))
    with case.sessions() as db:
        assert db.scalar(select(func.count()).select_from(ReleaseReceipt)) == 1


def test_receipt_insert_failure_rolls_back_authorization_and_audit(case, endpoint):
    def fail(*_):
        raise RuntimeError("fictional private receipt fault")

    event.listen(ReleaseReceipt, "before_insert", fail)
    try:
        response = endpoint()
    finally:
        event.remove(ReleaseReceipt, "before_insert", fail)
    assert response.status_code == 500 and "supporting_ids" not in response.json()
    assert "private" not in response.text
    with case.sessions() as db:
        assert not db.scalars(select(AuditEvent)).all()
        assert not db.scalars(select(ReleaseReceipt)).all()
        assert not db.scalars(select(ReceiptEvidence)).all()


def test_production_routes_and_migration_defaults(auth_context):
    client, engine = auth_context
    assert not any(
        "recommendations" in path for path in client.get("/openapi.json").json()["paths"]
    )
    with Session(engine) as db:
        assert {d.dataset: d.status for d in db.scalars(select(ReleaseDomain))} == {
            "official_historical": "disabled",
            "fictional_fixture": "disabled",
        }
