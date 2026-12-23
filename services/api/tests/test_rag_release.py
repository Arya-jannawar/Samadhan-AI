"""Fictional release authority and receipt tests. No external provider or production finalizer."""

from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_clarification_migration import runner
from test_rag_pipeline import fixture_row, fixture_spec
from test_rag_retrieval import seed

from app.models import AuditEvent
from app.models.rag_release import (
    ActorAuthorizationVersion,
    HistoricalApprovalRevision,
    QueryProjectionRevision,
    ReceiptEvidence,
    ReleaseDomain,
    ReleaseGeneration,
    ReleaseReceipt,
    ResolutionAttestation,
)
from app.rag.release import (
    ReceiptMismatch,
    ReleaseCandidate,
    SelectedEvidence,
    append_receipt,
    validate_candidate,
)
from app.rag.vector_store import Generation, GenerationSearch, SealedHit
from app.services.audit import RAG_OUTCOMES, AuditInput, append_audit


def audit_input(actor, target, outcome, reason, **extra):
    extra.setdefault("correlation_id", str(uuid4()))
    return AuditInput(
        actor_type="HUMAN",
        actor_id=str(actor),
        action="rag.recommendation",
        target_type="grievance",
        target_id=str(target),
        outcome=outcome,
        reason_code=reason,
        **extra,
    )


def event(db, *args, **kwargs):
    return append_audit(db, audit_input(*args, **kwargs))


def test_audit_matrix_and_redaction(auth_context):
    with Session(auth_context[1]) as db, db.begin():
        actor, target, correlation = uuid4(), uuid4(), str(uuid4())
        for outcome in {o for o, _ in RAG_OUTCOMES}:
            for reason in {r for _, r in RAG_OUTCOMES}:
                resource = "unresolved" if outcome == "denied" else target
                if (outcome, reason) in RAG_OUTCOMES:
                    assert (
                        event(
                            db, actor, resource, outcome, reason, correlation_id=correlation
                        ).correlation_id
                        == correlation
                    )
                else:
                    with pytest.raises(ValueError):
                        event(db, actor, resource, outcome, reason)
        for resource, outcome, reason in [
            (target, "denied", "resource_unavailable"),
            ("unresolved", "advisory", "verified_resolution_evidence"),
            (target, "unavailable", "private provider message"),
        ]:
            with pytest.raises(ValueError):
                event(db, actor, resource, outcome, reason)
        with pytest.raises(ValueError):
            event(
                db, actor, target, "unavailable", "authority_unavailable", correlation_id="private"
            )
        with pytest.raises(ValueError):
            append_audit(
                db,
                AuditInput(
                    "HUMAN",
                    str(actor),
                    "authorization.check",
                    "grievance",
                    str(target),
                    "advisory",
                    "verified_resolution_evidence",
                ),
            )
        denied = audit_input(actor, "unresolved", "denied", "resource_unavailable")
        decision = uuid4()
        append_receipt(db, decision_id=decision, audit=denied)
        receipt = db.get(ReleaseReceipt, str(decision))
        assert receipt.grievance_id is receipt.domain_id is receipt.generation_id is None
        assert not db.scalars(select(ReceiptEvidence)).all()


@pytest.fixture
def authority(auth_context):
    with Session(auth_context[1], expire_on_commit=False) as db:
        data = seed(db)
        spec = fixture_spec()
        row = fixture_row(spec, department=UUID(data.department), category=UUID(data.category.id))
        hist = UUID(data.history.id)
        from app.models.rag_release import GenerationIntegrity

        generation = Generation(
            id=uuid4(), count=1, spec=spec, artifact_sha256="a" * 64, manifest_sha256="b" * 64
        )
        hit = SealedHit(
            historical_id=hist,
            similarity=1.0,
            metadata=row.metadata,
            provenance=row.provenance,
            sanitized_digest=row.sanitized_digest,
        )
        searched = GenerationSearch(generation=generation, hits=(hit,))
        domain = db.scalar(select(ReleaseDomain).where(ReleaseDomain.dataset == spec.dataset))
        domain.status = "enabled"
        domain.epoch += 1
        db.add(ActorAuthorizationVersion(actor_id=data.officer.id, version=1))
        db.flush()
        db.add(
            ReleaseGeneration(
                id=str(generation.id),
                domain_id=domain.id,
                active_slot=1,
                dataset_version=spec.dataset_version,
                policy_version=spec.policy_version,
                model_id=spec.model.model_id,
                model_revision=spec.model.model_revision,
                index_version=spec.index_version,
                contract_version=spec.contract_version,
                dimensions=spec.model.dimensions,
                row_count=generation.count,
            )
        )
        proj, att = uuid4(), uuid4()
        args = dict(
            domain_id=domain.id, digest=row.sanitized_digest, status="approved", active_slot=1
        )
        db.add(
            QueryProjectionRevision(
                id=str(proj),
                grievance_id=data.grievance.id,
                grievance_version=1,
                policy_version=spec.policy_version,
                **args,
            )
        )
        doc = str(row.provenance.document_revision)
        db.add(
            HistoricalApprovalRevision(
                id=doc,
                historical_id=str(hist),
                dataset_version=spec.dataset_version,
                policy_version=spec.policy_version,
                **args,
            )
        )
        db.flush()
        db.add(
            ResolutionAttestation(
                id=str(att), historical_id=str(hist), document_revision=doc, **args
            )
        )
        db.flush()
        db.add(
            GenerationIntegrity(
                generation_id=str(generation.id),
                artifact_format="sqlite-f32le-v1",
                artifact_sha256=generation.artifact_sha256,
                manifest_sha256=generation.manifest_sha256,
            )
        )
        db.flush()
        candidate = ReleaseCandidate(
            decision_id=uuid4(),
            actor_id=UUID(data.officer.id),
            grievance_id=UUID(data.grievance.id),
            grievance_version=1,
            actor_version=1,
            domain_id=UUID(domain.id),
            domain_epoch=domain.epoch,
            projection_revision=proj,
            projection_digest=row.sanitized_digest,
            generation_id=generation.id,
            evidence=(
                SelectedEvidence(
                    historical_id=hist,
                    document_revision=UUID(doc),
                    sanitized_digest=row.sanitized_digest,
                    attestation_revision=att,
                ),
            ),
        )
        yield db, candidate, searched


def test_receipt_binding_and_duplicate_decisions(authority):
    db, c, searched = authority
    audit = audit_input(c.actor_id, c.grievance_id, "advisory", "verified_resolution_evidence")
    append_receipt(db, decision_id=c.decision_id, audit=audit, candidate=c, searched=searched)
    receipt = db.get(ReleaseReceipt, str(c.decision_id))
    item = db.get(ReceiptEvidence, (str(c.decision_id), 1))
    assert (receipt.actor_version, receipt.generation_id, receipt.projection_digest) == (
        c.actor_version,
        str(c.generation_id),
        c.projection_digest,
    )
    assert (item.historical_id, item.document_revision, item.digest, item.attestation_revision) == (
        str(c.evidence[0].historical_id),
        str(c.evidence[0].document_revision),
        c.evidence[0].sanitized_digest,
        str(c.evidence[0].attestation_revision),
    )
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            text("UPDATE rag_release_receipts SET domain_id=:domain WHERE decision_id=:decision"),
            {"domain": str(uuid4()), "decision": str(c.decision_id)},
        )
    foreign_domain = db.scalar(select(ReleaseDomain.id).where(ReleaseDomain.id != str(c.domain_id)))
    other = str(uuid4())
    generation = db.get(ReleaseGeneration, str(c.generation_id))
    db.add(
        ReleaseGeneration(
            id=other,
            domain_id=foreign_domain,
            index_version=generation.index_version,
            contract_version=generation.contract_version,
            dimensions=generation.dimensions,
            row_count=generation.row_count,
            dataset_version=generation.dataset_version,
            policy_version=generation.policy_version,
            model_id=generation.model_id,
            model_revision=generation.model_revision,
        )
    )
    db.flush()
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(text("UPDATE rag_release_receipts SET generation_id=:other"), {"other": other})
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(text("INSERT INTO rag_release_receipts SELECT * FROM rag_release_receipts"))


def test_invalid_or_stale_candidate(authority):
    db, c, hits = authority
    for invalid in [
        dict(evidence=c.evidence * 2),
        dict(evidence=()),
        dict(actor_version=True),
        dict(evidence=c.evidence * 51),
        dict(decision_id=str(c.decision_id)),
    ]:
        with pytest.raises(ValidationError):
            ReleaseCandidate.model_validate(c.model_dump() | invalid)
    for invalid, reason in [
        (dict(generation_id=uuid4()), "generation_incompatible"),
        (dict(domain_epoch=c.domain_epoch + 1), "stale_candidate"),
        (dict(domain_id=uuid4()), "authority_unavailable"),
        (dict(projection_revision=uuid4()), "projection_unapproved"),
        (dict(actor_version=99), "stale_candidate"),
        (dict(projection_digest="0" * 64), "stale_candidate"),
    ]:
        with pytest.raises(ReceiptMismatch, match=reason):
            validate_candidate(db, c.model_copy(update=invalid), hits)
    for field, value, reason in [
        ("attestation_revision", uuid4(), "resolution_unverified"),
        ("document_revision", uuid4(), "evidence_mismatch"),
        ("sanitized_digest", "f" * 64, "evidence_mismatch"),
    ]:
        altered = c.model_copy(
            update={"evidence": (c.evidence[0].model_copy(update={field: value}),)}
        )
        with pytest.raises(ReceiptMismatch, match=reason):
            validate_candidate(db, altered, hits)
    domain = db.get(ReleaseDomain, str(c.domain_id))
    domain.epoch += 1
    domain.status = "disabled"
    db.flush()
    with pytest.raises(ReceiptMismatch, match="domain_not_ready"):
        validate_candidate(db, c, hits)


def test_migration_and_retention(tmp_path):
    run, engine = runner(tmp_path / "fictional-receipts.sqlite")
    run("upgrade", "d19b4c82e713")
    actor, audit_id = str(uuid4()), str(uuid4())
    with engine.begin() as con:
        con.execute(
            text(
                "INSERT INTO users(id,email,password_hash,display_name) VALUES(:id,'fixture@example.invalid','fixture','Fictional')"
            ),
            {"id": actor},
        )
        con.execute(
            text(
                "INSERT INTO audit_events(id,actor_id,action,target_type,target_id,reason) VALUES(:id,:actor,'protected.mutation','system','unresolved','fictional prior audit')"
            ),
            {"id": audit_id, "actor": actor},
        )
    run("upgrade", "head")
    with Session(engine) as db, db.begin():
        assert db.get(AuditEvent, audit_id).reason == "fictional prior audit"
        assert db.get(ActorAuthorizationVersion, actor).version == 1
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(text("UPDATE actor_authorization_versions SET version=version"))
        assert {d.status for d in db.scalars(select(ReleaseDomain))} == {"disabled"}
        assert not db.scalars(select(ReleaseGeneration)).all()
    run("downgrade", "d19b4c82e713")
    run("upgrade", "head")
    with Session(engine) as db, db.begin():
        assert db.get(ActorAuthorizationVersion, actor).version == 1
        a = audit_input(actor, "unresolved", "denied", "resource_unavailable")
        append_receipt(db, decision_id=UUID(audit_id), audit=a)
    assert "retention procedure" in run("downgrade", "d19b4c82e713", expected=1).stderr
    with engine.connect() as con:
        assert con.scalar(text("SELECT count(*) FROM rag_release_receipts")) == 1
    engine.dispose()


def test_router_remains_unmounted():
    from app.main import app

    assert not any("recommendations" in path for path in app.openapi()["paths"])


def test_mismatched_candidate_never_appends_decision(authority):
    db, c, hits = authority
    before = db.scalar(select(func.count()).select_from(AuditEvent))
    denied = audit_input(c.actor_id, "unresolved", "denied", "resource_unavailable")
    with pytest.raises(ReceiptMismatch, match="invalid_receipt"):
        append_receipt(db, decision_id=c.decision_id, audit=denied, candidate=c, searched=hits)
    advisory = audit_input(c.actor_id, c.grievance_id, "advisory", "verified_resolution_evidence")
    with pytest.raises(ReceiptMismatch, match="evidence_mismatch"):
        append_receipt(db, decision_id=uuid4(), audit=advisory, candidate=c, searched=hits)
    approval = db.get(HistoricalApprovalRevision, str(c.evidence[0].document_revision))
    approval.status = "revoked"
    approval.active_slot = None
    db.flush()
    with pytest.raises(ReceiptMismatch, match="no_eligible_history"):
        append_receipt(db, decision_id=c.decision_id, audit=advisory, candidate=c, searched=hits)
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == before
    assert db.get(ReleaseReceipt, str(c.decision_id)) is None


def test_withdrawal_preserves_retained_receipt(authority):
    from app.rag.release_authority import revoke_revision

    db, candidate, searched = authority
    audit = audit_input(
        candidate.actor_id, candidate.grievance_id, "advisory", "verified_resolution_evidence"
    )
    append_receipt(
        db, decision_id=candidate.decision_id, audit=audit, candidate=candidate, searched=searched
    )
    db.commit()
    selected = candidate.evidence[0]
    with db.begin():
        revoke_revision(
            db,
            "fictional_fixture",
            candidate.domain_epoch,
            HistoricalApprovalRevision,
            selected.document_revision,
        )
    with db.begin():
        child = db.get(ReceiptEvidence, (str(candidate.decision_id), 1))
        assert child.document_revision == str(selected.document_revision)
        assert child.attestation_revision == str(selected.attestation_revision)
        assert child.digest == selected.sanitized_digest
        assert db.get(ResolutionAttestation, child.attestation_revision).status == "revoked"
