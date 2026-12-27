"""Fictional import and release rehearsals in separate disposable databases."""

from dataclasses import replace
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from test_dataset_importer import fictional as fictional
from test_dataset_semantics import encode, fictional_row
from test_rag_finalization import case as case
from test_rag_finalization import run
from test_rag_pipeline import fixture_row, fixture_spec

from app.models import (
    AuditEvent,
    Category,
    HistoricalApprovalRevision,
    HistoricalGrievance,
    ImportRun,
    ReceiptEvidence,
    ReleaseDomain,
    ReleaseGeneration,
    ReleaseReceipt,
    ResolutionAttestation,
)
from app.rag.preprocessing import (
    ApprovalAuthority,
    ApprovalSnapshot,
    ApprovedField,
    DocumentApproval,
    approved_document,
    content_digest,
    render_fields,
)
from app.rag.release_authority import attest_resolution, publish_history, revoke_revision
from app.services import dataset_importer, dataset_semantics
from app.services.dataset_semantics import CATEGORIES, HEADERS, HISTORY
from app.services.release_writers import set_category_privacy


def test_accepted_import_cannot_enter_fixture_review_authority(fictional, monkeypatch, tmp_path):
    db, paths, _, _ = fictional
    monkeypatch.setattr(dataset_semantics, "EXPECTED_COUNTS", dataset_importer.EXPECTED_COUNTS)
    for name, path in paths.items():
        row = fictional_row(name)
        if name in (CATEGORIES, HISTORY):
            row["identity_hiding"] = "False"
        if name == HISTORY:
            row.update(
                status="Resolved",
                resolution_date="2024-03-02",
                resolution_text="Fictional private narrative",
                resolution_actor="HUMAN_OFFICER",
            )
        other = row | {HEADERS[name][0]: row[HEADERS[name][0]] + "2"}
        if name == HISTORY:
            other.update(status="Closed", resolution_actor="AI_SYSTEM_DEMO", ai_auto_closed="True")
        path.write_bytes(encode(name, [row, other]))
    report, results = dataset_importer.OfficialDatasetImporter(db, paths).import_hackfusion()
    assert report.outcome == "accepted" and all(r.imported for r in results)
    spec = fixture_spec()
    with db.begin():
        ids = tuple(UUID(x) for x in db.scalars(select(HistoricalGrievance.id)))
        assert len(ids) == 2
        assert db.scalar(select(func.count()).select_from(ImportRun)) == 3
        assert all(
            not c.is_sensitive and not c.is_identity_hiding for c in db.scalars(select(Category))
        )
        recorded = db.scalar(select(ImportRun.checksum).where(ImportRun.dataset_name == HISTORY))
        assert recorded == sha256(paths[HISTORY].read_bytes()).hexdigest()
        history = db.get(HistoricalGrievance, str(ids[0]))
        sample = fixture_row(
            spec, department=UUID(history.department_id), category=UUID(history.category_id)
        )
        fields = (ApprovedField(code="sanitized_summary", value="Fictional reviewed issue"),)
        proposal = DocumentApproval(
            historical_id=ids[0],
            metadata=sample.metadata,
            provenance=sample.provenance,
            fields=fields,
            sanitized_digest=content_digest(render_fields(fields)),
            status="approved",
        )
        # Exercise only field projection here. No manifest or SQL approval has been issued.
        projected = approved_document(db, proposal)
        assert projected.approved_text == "sanitized_summary: Fictional reviewed issue"
        assert set(projected.model_dump()) == {
            "historical_id",
            "metadata",
            "provenance",
            "approved_text",
        }
        for field in (
            "complaint_text",
            "resolution_text",
            "broad_location_locality",
            "broad_location_taluka",
            "citizen_feedback",
        ):
            assert history.source_payload[field] not in projected.model_dump_json()
        epoch = db.scalar(select(ReleaseDomain.epoch).where(ReleaseDomain.dataset == spec.dataset))
    manifest = tmp_path / "fictional-proposal.json"
    manifest.write_text(
        ApprovalSnapshot(
            dataset=spec.dataset,
            dataset_version=spec.dataset_version,
            policy_version=spec.policy_version,
            historical_ids=ids,
            approvals=(proposal,),
            complete=True,
        ).model_dump_json(),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="without imports"), db.begin():
        publish_history(db, spec, epoch, ApprovalAuthority(manifest), ids[0])
    with db.begin():
        for model in (
            HistoricalApprovalRevision,
            ResolutionAttestation,
            ReleaseGeneration,
            ReleaseReceipt,
        ):
            assert db.scalar(select(func.count()).select_from(model)) == 0
        assert {(d.status, d.epoch) for d in db.scalars(select(ReleaseDomain))} == {
            ("disabled", epoch)
        }


def evidence_rows(db, decision):
    table = ReceiptEvidence.__table__
    return db.execute(
        select(table).where(table.c.decision_id == str(decision)).order_by(table.c.position)
    ).all()


@pytest.mark.parametrize("withdraw", [HistoricalApprovalRevision, ResolutionAttestation])
def test_supported_withdrawal_filters_next_decision_and_retains_first(case, withdraw):
    original = case.request.id
    assert run(case).supporting_ids == case.ids
    entry = case.entries[0]
    revision = entry.provenance.document_revision
    attestation = UUID(case.attestations[0])
    target = revision if withdraw is HistoricalApprovalRevision else attestation
    with case.sessions.begin() as db:
        receipt = db.get(ReleaseReceipt, str(original))
        audit_id = receipt.audit_event_id
        before = evidence_rows(db, original)
        assert len(before) == 2 and db.get(AuditEvent, audit_id).outcome == "advisory"
        revoke_revision(db, case.backend.spec.dataset, case.bound.domain_epoch, withdraw, target)
    with case.sessions() as db:
        current = db.get(ReleaseDomain, str(case.bound.domain_id))
        assert current.epoch == case.bound.domain_epoch + 1
        projection = case.bound.model_copy(update={"domain_epoch": current.epoch})
        assert db.get(ResolutionAttestation, str(attestation)).status == "revoked"
        assert db.get(HistoricalApprovalRevision, str(revision)).status == (
            "revoked" if withdraw is HistoricalApprovalRevision else "approved"
        )
    # Supply the current epoch so a stale query alone cannot explain the withheld ID.
    case.backend = replace(case.backend, query_projection=lambda _: projection)
    case.request = replace(case.request, id=uuid4())
    remaining = tuple(hid for hid in case.ids if hid != entry.historical_id)
    assert run(case).supporting_ids == remaining
    with case.sessions() as db:
        assert evidence_rows(db, original) == before
        assert db.get(ReleaseReceipt, str(original)).audit_event_id == audit_id
        assert db.get(AuditEvent, audit_id).outcome == "advisory"
        assert tuple(UUID(r.historical_id) for r in evidence_rows(db, case.request.id)) == remaining


def test_replacement_needs_fresh_attestation_and_current_privacy(case, tmp_path):
    # Simulated review through the existing trusted writer, with no claim of reviewer identity.
    entry = case.entries[0]
    new_revision = uuid4()
    updated = entry.model_copy(
        update={
            "provenance": entry.provenance.model_copy(update={"document_revision": new_revision})
        }
    )
    snap = case.backend.authority.current()
    path = tmp_path / "fictional-replacement.json"
    path.write_text(
        snap.model_copy(update={"approvals": (updated, case.entries[1])}).model_dump_json(),
        encoding="utf-8",
    )
    authority = ApprovalAuthority(path)
    epoch = case.bound.domain_epoch
    with case.sessions.begin() as db:
        assert publish_history(db, case.backend.spec, epoch, authority, entry.historical_id) == str(
            new_revision
        )
    with case.sessions.begin() as db:
        assert db.get(ResolutionAttestation, case.attestations[0]).status == "revoked"
        assert (
            db.scalar(
                select(ResolutionAttestation.id).where(
                    ResolutionAttestation.document_revision == str(new_revision)
                )
            )
            is None
        )
    with (
        pytest.raises(ValueError, match="Historical revision mismatch"),
        case.sessions.begin() as db,
    ):
        attest_resolution(db, snap.dataset, epoch + 1, entry)
    # A later policy tightening must also bar an otherwise correctly revision-bound attestation.
    with case.sessions.begin() as db:
        set_category_privacy(
            db, str(entry.metadata.category_id), sensitive=True, identity_hiding=False
        )
    with (
        pytest.raises(ValueError, match="Verified resolution required"),
        case.sessions.begin() as db,
    ):
        attest_resolution(db, snap.dataset, epoch + 2, updated)
    with case.sessions() as db:
        assert (
            db.scalar(
                select(ResolutionAttestation.id).where(
                    ResolutionAttestation.document_revision == str(new_revision)
                )
            )
            is None
        )
