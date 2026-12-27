"""Transactional finalization on fictional data. No network, models or production domains."""

from dataclasses import replace
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from test_rag_pipeline import fixture_row, fixture_spec
from test_rag_retrieval import seed

from app.core.errors import DomainError
from app.models import (
    ActorAuthorizationVersion,
    AuditEvent,
    Category,
    Grievance,
    GrievanceDraft,
    HistoricalApprovalRevision,
    HistoricalGrievance,
    QueryProjectionRevision,
    ReceiptEvidence,
    ReleaseDomain,
    ReleaseGeneration,
    ReleaseReceipt,
    ResolutionAttestation,
    User,
    UserRole,
)
from app.rag import finalization as flow
from app.rag import release
from app.rag.embeddings import E5Embedder
from app.rag.generation_authority import record_generation
from app.rag.integrated import ApprovedQueryProjection, IntegratedRecommendations
from app.rag.preparation import RevisionedProjection
from app.rag.preprocessing import (
    ApprovalAuthority,
    ApprovalSnapshot,
    ApprovedField,
    DocumentApproval,
    content_digest,
    render_fields,
)
from app.rag.release_authority import attest_resolution, publish_history, publish_projection
from app.rag.sqlite_storage import SQLiteGenerationStorage
from app.rag.vector_store import LocalVectorStore


@pytest.fixture
def case(auth_context, tmp_path):
    class FinalSession(Session):
        pass

    sessions = sessionmaker(auth_context[1], class_=FinalSession, expire_on_commit=False)
    spec = fixture_spec()
    with sessions() as db:
        data = seed(db)
        hist = HistoricalGrievance(
            external_id="fictional-next",
            category_id=data.category.id,
            department_id=data.department,
            source_payload={},
        )
        db.add_all([hist, ActorAuthorizationVersion(actor_id=data.officer.id, version=1)])
        db.commit()
    ids = [UUID(data.history.id), UUID(hist.id)]
    entries = []
    rows = []
    for hid in ids:
        row = fixture_row(spec, department=UUID(data.department), category=UUID(data.category.id))
        fields = (
            ApprovedField(code="issue_type", value="Fictional issue"),
            ApprovedField(code="verified_resolution", value="Fictional reviewed resolution"),
        )
        digest = content_digest(render_fields(fields))
        entries.append(
            DocumentApproval(
                historical_id=hid,
                metadata=row.metadata,
                provenance=row.provenance,
                fields=fields,
                sanitized_digest=digest,
                status="approved",
            )
        )
        rows.append(row.model_copy(update={"historical_id": hid, "sanitized_digest": digest}))
    snap = ApprovalSnapshot(
        dataset=spec.dataset,
        dataset_version=spec.dataset_version,
        policy_version=spec.policy_version,
        historical_ids=tuple(ids),
        complete=True,
        approvals=tuple(entries),
    )
    path = tmp_path / "fictional.json"
    path.write_text(snap.model_dump_json(), encoding="utf8")
    authority = ApprovalAuthority(path)
    store = LocalVectorStore(tmp_path, SQLiteGenerationStorage("stdlib"))
    generation = store.publish(
        spec,
        tuple(rows),
        previous=None,
        revalidate=lambda: None,
        manifest_sha256=snap.manifest_digest(),
    )
    epoch = 1
    attestations = []
    for entry in entries:
        with sessions.begin() as db:
            publish_history(db, spec, epoch, authority, entry.historical_id)
        with sessions.begin() as db:
            attestations.append(attest_resolution(db, spec.dataset, epoch + 1, entry))
        epoch += 2
    with sessions.begin() as db:
        record_generation(
            db, store, authority, spec, generation, expected_epoch=epoch, previous_id=None
        )
    text = "Approved fictional query"
    projection = ApprovedQueryProjection(
        grievance_id=UUID(data.grievance.id),
        grievance_version=1,
        policy_version=spec.policy_version,
        status="approved",
        sanitized_text=text,
        sanitized_digest=content_digest(text),
    )
    with sessions.begin() as db:
        revision = publish_projection(db, spec.dataset, epoch + 1, projection)
    with sessions.begin() as db:
        domain = db.scalar(select(ReleaseDomain).where(ReleaseDomain.dataset == spec.dataset))
        # Simulate an eligible state exclusively inside this disposable fictional DB.
        domain.status = "enabled"
        domain.epoch += 1
    bound = RevisionedProjection(
        **projection.model_dump(),
        domain_id=UUID(domain.id),
        domain_epoch=domain.epoch,
        revision=UUID(revision),
    )
    encoded = []

    def encode(texts):
        encoded.extend(texts)
        return [rows[0].embedding for _ in texts]

    backend = IntegratedRecommendations(spec, E5Embedder(encode), store, authority, lambda _: bound)
    return SimpleNamespace(
        sessions=sessions,
        request=flow.Decision(uuid4(), UUID(data.officer.id), UUID(data.grievance.id), uuid4()),
        backend=backend,
        encoded=encoded,
        ids=tuple(sorted(ids)),
        bound=bound,
        data=data,
        attestations=attestations,
        entries=entries,
        generation=generation,
    )


def run(case):
    return flow.finalize(case.sessions, case.backend, case.request, 2)


def test_acknowledged_exact_order_and_replay(case):
    result = run(case)
    assert (
        result.status == "advisory"
        and result.supporting_ids == case.ids
        and result.human_review_required
    )
    assert case.encoded == ["query: " + case.bound.sanitized_text]
    assert not run(case).supporting_ids
    with case.sessions() as db:
        receipt = db.get(ReleaseReceipt, str(case.request.id))
        evidence = db.scalars(select(ReceiptEvidence).order_by(ReceiptEvidence.position)).all()
        assert tuple(UUID(e.historical_id) for e in evidence) == result.supporting_ids
        assert receipt.projection_revision == str(case.bound.revision)
        assert receipt.projection_digest == case.bound.sanitized_digest
        assert receipt.generation_id == str(case.generation.id)
        assert db.scalar(select(func.count()).select_from(ReleaseReceipt)) == 1
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.action == "rag.recommendation")
            )
            == 1
        )
        row = db.get(Grievance, str(case.request.grievance))
        assert (row.version, row.status) == (1, "routed")


@pytest.mark.parametrize(
    "fault,expected",
    [
        ("digest", "unavailable"),
        ("legacy", "unavailable"),
        ("absent_resolver", "unavailable"),
        ("revoked", "insufficient_evidence"),
        ("absent_sql", "insufficient_evidence"),
        ("disabled", "unavailable"),
        ("actor_version_missing", "unavailable"),
    ],
)
def test_preparation_fails_before_embedding(case, fault, expected):
    p = case.bound
    if fault == "digest":
        text = "Different fictional query"
        p = p.model_copy(update={"sanitized_text": text, "sanitized_digest": content_digest(text)})
    elif fault == "legacy":
        p = ApprovedQueryProjection.model_validate(
            p.model_dump(exclude={"revision", "domain_epoch", "domain_id"})
        )
    elif fault == "absent_resolver":
        p = None
    else:
        with case.sessions.begin() as db:
            if fault in ("revoked", "absent_sql"):
                row = db.get(QueryProjectionRevision, str(p.revision))
                if fault == "revoked":
                    row.status, row.active_slot = "revoked", None
                else:
                    db.delete(row)
            elif fault == "disabled":
                row = db.get(ReleaseDomain, str(p.domain_id))
                row.status = "disabled"
                row.epoch += 1
            else:
                db.delete(db.get(ActorAuthorizationVersion, str(case.request.actor)))
    case.backend = replace(case.backend, query_projection=lambda _: p)
    result = run(case)
    assert result.status == expected and not result.supporting_ids and not case.encoded


@pytest.mark.parametrize(
    "fault", ["inactive", "revoked_role", "reassigned", "draft", "privacy", "review"]
)
def test_final_authorization_denies_even_without_version_increment(case, monkeypatch, fault):
    original = flow._locked_outcome

    def change(db, request, prepared):
        with case.sessions.begin() as writer:
            row = writer.get(Grievance, str(request.grievance))
            if fault == "inactive":
                writer.get(User, str(request.actor)).is_active = False
            elif fault == "revoked_role":
                writer.execute(delete(UserRole).where(UserRole.user_id == str(request.actor)))
            elif fault == "reassigned":
                row.department_id = case.data.other
            elif fault == "draft":
                draft = writer.get(GrievanceDraft, row.source_draft_id)
                draft.owner_id = draft.confirmed_by_id = case.data.admin.id
            elif fault == "privacy":
                writer.get(Category, row.category_id).is_identity_hiding = True
            else:
                row.human_review_required = True
        return original(db, request, prepared)

    monkeypatch.setattr(flow, "_locked_outcome", change)
    with pytest.raises(DomainError) as err:
        run(case)
    assert err.value.status_code == 404 and len(case.encoded) == 1
    with case.sessions() as db:
        receipt = db.get(ReleaseReceipt, str(case.request.id))
        assert receipt.outcome == "denied" and receipt.grievance_id is None
        assert db.get(AuditEvent, receipt.audit_event_id).target_id == "unresolved"
        assert not db.scalars(select(ReceiptEvidence)).all()


@pytest.mark.parametrize("fault", ["approval", "attestation", "generation", "projection", "epoch"])
def test_revalidation_suppresses_stale_evidence(case, monkeypatch, fault):
    original = flow._locked_outcome
    calls = []

    def change(db, request, prepared):
        if not calls:
            with case.sessions.begin() as writer:
                if fault in ("approval", "attestation"):
                    for entry, att in zip(case.entries, case.attestations, strict=True):
                        row = (
                            writer.get(
                                HistoricalApprovalRevision, str(entry.provenance.document_revision)
                            )
                            if fault == "approval"
                            else writer.get(ResolutionAttestation, att)
                        )
                        row.status, row.active_slot = "revoked", None
                elif fault == "generation":
                    old = writer.get(ReleaseGeneration, str(case.generation.id))
                    old.active_slot = None
                    writer.flush()
                    writer.add(
                        ReleaseGeneration(
                            **{
                                col.name: getattr(old, col.name)
                                for col in old.__table__.columns
                                if col.name not in ("id", "active_slot")
                            },
                            id=str(uuid4()),
                            active_slot=1,
                        )
                    )
                elif fault == "projection":
                    row = writer.get(QueryProjectionRevision, str(case.bound.revision))
                    row.status, row.active_slot = "revoked", None
                    writer.flush()
                    writer.add(
                        QueryProjectionRevision(
                            id=str(uuid4()),
                            domain_id=row.domain_id,
                            grievance_id=row.grievance_id,
                            grievance_version=row.grievance_version,
                            policy_version=row.policy_version,
                            digest=row.digest,
                            status="approved",
                            active_slot=1,
                        )
                    )
                else:
                    writer.get(ReleaseDomain, str(case.bound.domain_id)).epoch += 1
        calls.append(1)
        return original(db, request, prepared)

    monkeypatch.setattr(flow, "_locked_outcome", change)
    assert not run(case).supporting_ids
    assert len(case.encoded) <= 2
    with case.sessions() as db:
        receipt = db.get(ReleaseReceipt, str(case.request.id))
        assert receipt.outcome in ("insufficient_evidence", "unavailable")
        assert not db.scalars(select(ReceiptEvidence)).all()


@pytest.mark.parametrize(
    "states,expected",
    [
        (["40001"], "advisory"),
        (["40P01"], "advisory"),
        (["55P03"], "advisory"),
        (["40001", "40001"], "unavailable"),
        (["08006"], "unavailable"),
    ],
)
def test_retry_only_after_rollback(case, monkeypatch, states, expected):
    original = flow._record
    remaining = list(states)

    def record(db, request, outcome):
        value = original(db, request, outcome)
        if remaining:
            error = RuntimeError("fictional driver fault")
            error.sqlstate = remaining.pop(0)
            raise OperationalError(None, None, error)
        return value

    monkeypatch.setattr(flow, "_record", record)
    assert run(case).status == expected
    assert len(case.encoded) == (1 if states == ["08006"] else 2)
    with case.sessions() as db:
        count = db.scalar(select(func.count()).select_from(ReleaseReceipt))
        assert count == (0 if states == ["08006"] else 1)
        if len(states) == 2:
            assert db.scalar(select(AuditEvent.reason_code)) == "consistency_retry_exhausted"


@pytest.mark.parametrize("fault", ["append", "flush", "before_commit", "after_commit"])
def test_no_release_or_blind_retry_on_audit_fault(case, monkeypatch, fault):
    reconciled = []
    reconcile = flow.reconcile_decision

    def observe(*args):
        reconciled.append(reconcile(*args))
        return reconciled[-1]

    monkeypatch.setattr(flow, "reconcile_decision", observe)

    def fail(*_):
        raise RuntimeError("private fictional fault")

    if fault == "append":
        monkeypatch.setattr(release, "append_audit", fail)
    else:

        def listener(db, *args):
            if not db.info.get("fault_injected") and db.info.get("release_writer_tx") is not None:
                db.info["fault_injected"] = True
                fail()

        event.listen(case.sessions.class_, "before_flush" if fault == "flush" else fault, listener)
    result = run(case)
    assert result.status == "unavailable" and not result.supporting_ids and len(case.encoded) == 1
    assert "private" not in result.model_dump_json()
    assert reconciled == ({"after_commit": [True], "before_commit": [False]}.get(fault, []))
    with case.sessions() as db:
        assert db.scalar(select(func.count()).select_from(ReleaseReceipt)) == int(
            fault == "after_commit"
        )
    if fault == "after_commit":
        assert not run(case).supporting_ids and len(case.encoded) == 1


def test_reprepared_candidate_uses_new_actor_version(case, monkeypatch):
    original = flow._locked_outcome
    seen = []

    def change(db, request, prepared):
        seen.append(prepared.candidate.actor_version)
        if len(seen) == 1:
            with case.sessions.begin() as writer:
                writer.get(ActorAuthorizationVersion, str(request.actor)).version += 1
        return original(db, request, prepared)

    monkeypatch.setattr(flow, "_locked_outcome", change)
    assert run(case).supporting_ids == case.ids and seen == [1, 2] and len(case.encoded) == 2


def test_official_backend_and_http_remain_disabled(case, auth_context):
    case.backend = replace(
        case.backend, spec=case.backend.spec.model_copy(update={"dataset": "official_historical"})
    )
    assert run(case).status == "unavailable" and not case.encoded
    assert not any(
        "recommendations" in route for route in auth_context[0].get("/openapi.json").json()["paths"]
    )
