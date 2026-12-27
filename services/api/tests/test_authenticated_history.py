"""Isolated imported fictional corpus; no organizer decisions or production activation."""

from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import sessionmaker
from test_authorization import make_user
from test_dataset_semantics import encode, fictional_row
from test_rag_pipeline import fixture_row, fixture_spec

from app.api.v1.auth import auth_settings
from app.core.errors import DomainError
from app.core.tokens import create_access_token
from app.models import (
    ActorAuthorizationVersion,
    Grievance,
    GrievanceDraft,
    HistoricalGrievance,
    ReceiptEvidence,
    ReleaseDomain,
    ReleaseReceipt,
)
from app.models.review import review_decisions
from app.rag.embeddings import E5Embedder
from app.rag.finalization import Decision, finalize
from app.rag.generation_authority import record_generation
from app.rag.indexer import rebuild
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
from app.rag.release_authority import publish_projection
from app.rag.reviewer import ReviewIntent, ReviewService, set_mandate
from app.rag.sqlite_storage import SQLiteGenerationStorage
from app.rag.vector_store import LocalVectorStore
from app.services import dataset_importer, dataset_semantics
from app.services.dataset_semantics import HEADERS, HISTORY
from app.services.release_writers import set_account_active, set_category_privacy


@pytest.fixture
def reviewed_case(auth_context, tmp_path, monkeypatch, request):
    client, engine = auth_context
    config = client.app.dependency_overrides[auth_settings]()
    sessions = sessionmaker(engine, expire_on_commit=False)
    paths = {}
    counts = dict.fromkeys(HEADERS, 1)
    monkeypatch.setattr(dataset_importer, "EXPECTED_COUNTS", counts)
    monkeypatch.setattr(dataset_semantics, "EXPECTED_COUNTS", counts)
    for name in HEADERS:
        row = fictional_row(name)
        if "identity_hiding" in row:
            row["identity_hiding"] = "False"
        paths[name] = tmp_path / (name + ".csv")
        paths[name].write_bytes(encode(name, [row]))
    checksum = sha256(paths[HISTORY].read_bytes()).hexdigest()
    with sessions() as db:
        batch = dataset_importer.OfficialDatasetImporter(db, paths)
        with pytest.raises(ValueError, match="inventory"):
            batch.import_hackfusion(review_dataset="official_historical")
        report, results = batch.import_hackfusion(review_dataset="fictional_fixture")
        assert report.outcome == "accepted" and all(r.imported for r in results)
        assert all(
            not r.imported for r in batch.import_hackfusion(review_dataset="fictional_fixture")[1]
        )
        history = db.scalar(select(HistoricalGrievance))
        dep = history.department_id
        people = [make_user(db, ("officer", dep)) for _ in range(3)]
        owner = make_user(db, ("citizen", None))
        for user in people:
            db.add(ActorAuthorizationVersion(actor_id=user.id, version=1))
        draft = GrievanceDraft(
            owner_id=owner.id,
            confirmed_by_id=owner.id,
            confirmed_at=datetime.now(UTC),
            state="confirmed",
            language="en",
            complaint_text="Fictional test",
        )
        db.add(draft)
        db.flush()
        grievance = Grievance(
            reference=str(uuid4()),
            source_draft_id=draft.id,
            owner_id=owner.id,
            category_id=history.category_id,
            department_id=dep,
            complaint_text=draft.complaint_text,
            language="en",
            status="routed",
            sensitive_snapshot=False,
            identity_hiding_snapshot=False,
            human_review_required=False,
        )
        db.add(grievance)
        db.commit()
    spec = fixture_spec().model_copy(update={"dataset_version": checksum})
    sample = fixture_row(spec, department=UUID(dep), category=UUID(history.category_id))
    fields = (
        ApprovedField(code="sanitized_summary", value="Fictional reviewed issue"),
        ApprovedField(code="verified_resolution", value="Separately corroborated fictional result"),
    )
    entry = DocumentApproval(
        historical_id=UUID(history.id),
        metadata=sample.metadata,
        provenance=sample.provenance,
        sanitized_digest=content_digest(render_fields(fields)),
        status="approved",
        fields=fields,
    )
    snap = ApprovalSnapshot(
        dataset=spec.dataset,
        dataset_version=checksum,
        policy_version=spec.policy_version,
        complete=True,
        historical_ids=(entry.historical_id,),
        approvals=(entry,),
    )
    path = tmp_path / "fixture.json"
    path.write_text(snap.model_dump_json(), encoding="utf8")
    service = ReviewService(sessions, config, spec, ApprovalAuthority(path))
    for person, op in [
        (0, "approve"),
        (0, "attest"),
        (1, "attest"),
        (1, "withdraw"),
        (0, "revoke"),
    ]:
        with sessions.begin() as db:
            set_mandate(db, people[person].id, dep, spec.dataset, op, granted=True)

    def domain():
        with sessions() as db:
            return db.scalar(select(ReleaseDomain).where(ReleaseDomain.dataset == spec.dataset))

    def intent(op):
        return ReviewIntent(
            operation=op,
            corroboration_digest=content_digest("separate fictional verification packet")
            if op == "attest"
            else None,
            expected_epoch=domain().epoch,
            historical_id=entry.historical_id,
            source_checksum=checksum,
            document_revision=entry.provenance.document_revision,
            digest=entry.sanitized_digest,
        )

    tokens = [create_access_token(u.id, config) for u in people]
    # The owner-run offline plugin supplies a verified E5 instance only when explicitly loaded.
    lab = request.config.pluginmanager.getplugin("services.api.benchmarks.offline_e5")
    encoder = (
        lab.encoder(request.config)
        if lab
        else E5Embedder(lambda texts: [sample.embedding for _ in texts])
    )
    return SimpleNamespace(**locals())


def prepare_release(c):
    doc = c.service.decide(c.tokens[0], c.intent("approve"), uuid4())
    with pytest.raises(DomainError):
        c.service.decide(c.tokens[0], c.intent("attest"), uuid4())
    att = c.service.decide(c.tokens[1], c.intent("attest"), uuid4())
    store = LocalVectorStore(c.tmp_path, SQLiteGenerationStorage("stdlib"))
    encoder = c.encoder
    with c.sessions() as db:
        generation = rebuild(db, c.spec, c.service.authority, encoder, store, previous=None)
    with c.sessions.begin() as db:
        record_generation(
            db,
            store,
            c.service.authority,
            c.spec,
            generation,
            expected_epoch=c.domain().epoch,
            previous_id=None,
        )
    q = ApprovedQueryProjection(
        grievance_id=UUID(c.grievance.id),
        grievance_version=1,
        policy_version=c.spec.policy_version,
        sanitized_text="Fictional query",
        sanitized_digest=content_digest("Fictional query"),
        status="approved",
    )
    with c.sessions.begin() as db:
        rev = publish_projection(db, c.spec.dataset, c.domain().epoch, q)
    with c.sessions.begin() as db:
        # Simulate ready state only on the isolated, explicitly fictional domain.
        domain = db.get(ReleaseDomain, c.domain().id)
        assert domain.dataset == "fictional_fixture" and domain.status == "disabled"
        domain.status = "enabled"
        domain.epoch += 1

    def current(_):
        d = c.domain()
        return RevisionedProjection(
            **q.model_dump(), domain_id=UUID(d.id), domain_epoch=d.epoch, revision=UUID(rev)
        )

    backend = IntegratedRecommendations(c.spec, encoder, store, c.service.authority, current)
    req = Decision(uuid4(), UUID(c.people[0].id), q.grievance_id, uuid4())
    return backend, req, doc, att


def test_authenticated_release_and_withdrawal(reviewed_case):
    c = reviewed_case
    backend, req, doc, att = prepare_release(c)
    assert finalize(c.sessions, backend, req, 1).supporting_ids == (c.entry.historical_id,)
    with c.sessions() as db:
        evidence = db.get(ReceiptEvidence, (str(req.id), 1))
        assert evidence.document_revision == str(doc) and evidence.attestation_revision == str(att)
        assert db.get(ReleaseReceipt, str(req.id)).audit_event_id
    action = c.intent("withdraw").model_copy(update={"attestation_id": att})
    with pytest.raises(DomainError):
        c.service.decide(c.tokens[2], action, uuid4())
    c.service.decide(c.tokens[1], action, uuid4())
    assert not finalize(c.sessions, backend, replace(req, id=uuid4()), 1).supporting_ids
    c.service.decide(c.tokens[0], c.intent("revoke"), uuid4())
    with c.sessions() as db:
        assert db.get(ReceiptEvidence, (str(req.id), 1)).digest == c.entry.sanitized_digest
        assert len(db.execute(select(review_decisions)).all()) == 4
        assert (
            db.scalar(
                select(ReleaseDomain.status).where(ReleaseDomain.dataset == "official_historical")
            )
            == "disabled"
        )


def test_reviewer_rejections_and_audit_rollback(reviewed_case):
    c = reviewed_case
    action = c.intent("approve")
    for token in ("", "invalid", c.tokens[2]):
        with pytest.raises(DomainError):
            c.service.decide(token, action, uuid4())
    for field, value in [
        ("source_checksum", "0" * 64),
        ("digest", "1" * 64),
        ("document_revision", uuid4()),
        ("expected_epoch", 0),
    ]:
        with pytest.raises(ValueError):
            c.service.decide(c.tokens[0], action.model_copy(update={field: value}), uuid4())

    def fail(conn, cursor, stmt, *args):
        if stmt.startswith("INSERT INTO rag_review_decisions"):
            raise RuntimeError("injected decision audit failure")

    event.listen(c.engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="injected"):
            c.service.decide(c.tokens[0], action, uuid4())
    finally:
        event.remove(c.engine, "before_cursor_execute", fail)
    assert c.domain().epoch == action.expected_epoch
    c.service.decide(c.tokens[0], action, uuid4())
    with c.sessions.begin() as db:
        set_mandate(db, c.people[0].id, c.dep, c.spec.dataset, "revoke", granted=False)
    with pytest.raises(DomainError):
        c.service.decide(c.tokens[0], c.intent("revoke"), uuid4())
    with c.sessions.begin() as db:
        set_category_privacy(db, c.history.category_id, sensitive=False, identity_hiding=True)
    with pytest.raises(ValueError):
        c.service.decide(c.tokens[1], c.intent("attest"), uuid4())
    with c.sessions.begin() as db:
        set_account_active(db, c.people[1].id, False)
    with pytest.raises(DomainError):
        c.service.decide(c.tokens[1], c.intent("attest"), uuid4())


def test_wrong_department_domain_and_retained_provenance(reviewed_case):
    from sqlalchemy.exc import IntegrityError

    from app.models import Department, UserRole
    from app.services.release_writers import set_role_assignment

    c = reviewed_case
    with c.sessions() as db:
        other = Department(
            external_id="fictional-unrelated", name="Fictional other", source_payload={}
        )
        db.add(other)
        db.flush()
        wrong = make_user(db, ("officer", other.id))
        db.add(ActorAuthorizationVersion(actor_id=wrong.id, version=1))
        db.commit()
    with c.sessions.begin() as db:
        set_mandate(db, wrong.id, c.dep, c.spec.dataset, "approve", granted=True)
    with pytest.raises(DomainError):
        c.service.decide(create_access_token(wrong.id, c.config), c.intent("approve"), uuid4())
    with c.sessions.begin() as db:
        role = db.scalar(select(UserRole.role_id).where(UserRole.user_id == c.people[0].id))
        set_role_assignment(db, c.people[0].id, role, c.dep, granted=False)
    with pytest.raises(DomainError):
        c.service.decide(c.tokens[0], c.intent("approve"), uuid4())
    with c.sessions.begin() as db:
        set_role_assignment(db, c.people[0].id, role, c.dep, granted=True)
    c.service.decide(c.tokens[0], c.intent("approve"), uuid4())
    with pytest.raises(IntegrityError), c.sessions.begin() as db:
        db.execute(review_decisions.delete())
    with c.sessions() as db:
        assert db.execute(select(review_decisions)).one()
    official = replace(c.service, spec=c.spec.model_copy(update={"dataset": "official_historical"}))
    with c.sessions.begin() as db:
        set_mandate(db, c.people[0].id, c.dep, "official_historical", "approve", granted=True)
    with c.sessions() as db:
        epoch = db.scalar(
            select(ReleaseDomain.epoch).where(ReleaseDomain.dataset == "official_historical")
        )
    with pytest.raises(ValueError, match="source"):
        official.decide(
            c.tokens[0], c.intent("approve").model_copy(update={"expected_epoch": epoch}), uuid4()
        )
