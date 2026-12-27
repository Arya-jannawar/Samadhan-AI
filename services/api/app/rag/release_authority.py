"""Trusted internal revision writers. Each call requires a fresh root transaction."""

from uuid import UUID, uuid4

from sqlalchemy import select

from app.models import (
    Category,
    Grievance,
    GrievanceDraft,
    HistoricalApprovalRevision,
    QueryProjectionRevision,
    ResolutionAttestation,
)
from app.models.review import review_sources
from app.rag.contracts import IndexSpec
from app.rag.integrated import ApprovedQueryProjection
from app.rag.preprocessing import (
    ApprovalAuthority,
    DocumentApproval,
    approved_document,
    validate_snapshot,
)
from app.services.grievance_resource import effective_grievance_privacy, load_authorizable_grievance
from app.services.release_locks import advance_domains, lock_domains, lock_rows


def lock_expected_domain(db, dataset, expected_epoch):
    (domain,) = lock_domains(db, (dataset,))
    if type(expected_epoch) is not int or domain.epoch != expected_epoch:
        raise ValueError("Stale domain epoch")
    return domain


def _retire(db, row):
    row.active_slot = None
    row.status = "revoked"
    db.flush()


def _publish(db, domain, row):
    db.add(row)
    advance_domains(db, [domain])
    db.flush()
    return row.id


def publish_projection(db, dataset, expected_epoch, projection: ApprovedQueryProjection):
    p = ApprovedQueryProjection.model_validate(projection.model_dump())
    domain = lock_expected_domain(db, dataset, expected_epoch)
    gid = str(p.grievance_id)
    records = lock_rows(db, Grievance, Grievance.id == gid, shared=True)
    if not records or p.status != "approved" or records[0].version != p.grievance_version:
        raise ValueError("Missing or stale query approval")
    row = records[0]
    lock_rows(db, GrievanceDraft, GrievanceDraft.id == row.source_draft_id, shared=True)
    previous = lock_rows(
        db,
        QueryProjectionRevision,
        QueryProjectionRevision.domain_id == domain.id,
        QueryProjectionRevision.grievance_id == gid,
        QueryProjectionRevision.active_slot == 1,
    )
    lock_rows(db, Category, Category.id == row.category_id, shared=True)
    if (
        load_authorizable_grievance(db, gid) is None
        or not effective_grievance_privacy(db, row).external_processing_allowed
    ):
        raise ValueError("Grievance ineligible")
    if previous:
        _retire(db, previous[0])
    return _publish(
        db,
        domain,
        QueryProjectionRevision(
            id=str(uuid4()),
            domain_id=domain.id,
            grievance_id=gid,
            grievance_version=row.version,
            policy_version=p.policy_version,
            digest=p.sanitized_digest,
            status="approved",
            active_slot=1,
        ),
    )


def _legacy_fixture_only(db, dataset):
    if dataset != "fictional_fixture" or db.scalar(select(review_sources.c.historical_id).limit(1)):
        raise ValueError("Authenticated reviewer required")


def publish_history(
    db, spec: IndexSpec, expected_epoch: int, authority: ApprovalAuthority, historical_id: UUID
):
    domain = lock_expected_domain(db, spec.dataset, expected_epoch)
    _legacy_fixture_only(db, spec.dataset)
    snapshot = authority.current()
    validate_snapshot(db, snapshot, spec)
    entry = next((item for item in snapshot.approvals if item.historical_id == historical_id), None)
    if entry is None:
        raise ValueError("Trusted approval unavailable")
    return _approve_locked(db, domain, entry)


def _approve_locked(db, domain, entry):
    p = entry.provenance
    lock_rows(db, Category, Category.id == str(entry.metadata.category_id), shared=True)
    if approved_document(db, entry) is None:
        raise ValueError("Historical approval ineligible")
    hist = str(entry.historical_id)
    if db.get(HistoricalApprovalRevision, str(p.document_revision)) is not None:
        raise ValueError("Document revision already recorded")
    previous = lock_rows(
        db,
        HistoricalApprovalRevision,
        HistoricalApprovalRevision.domain_id == domain.id,
        HistoricalApprovalRevision.historical_id == hist,
        HistoricalApprovalRevision.active_slot == 1,
    )
    if previous:
        _withdraw_document(db, previous[0])
    return _publish(
        db,
        domain,
        HistoricalApprovalRevision(
            id=str(p.document_revision),
            historical_id=hist,
            domain_id=domain.id,
            digest=entry.sanitized_digest,
            dataset_version=p.dataset_version,
            policy_version=p.policy_version,
            status="approved",
            active_slot=1,
        ),
    )


def _withdraw_document(db, row):
    attestations = lock_rows(
        db,
        ResolutionAttestation,
        ResolutionAttestation.domain_id == row.domain_id,
        ResolutionAttestation.document_revision == row.id,
        ResolutionAttestation.active_slot == 1,
    )
    for attestation in attestations:
        _retire(db, attestation)
    _retire(db, row)


def attest_resolution(db, dataset, expected_epoch, reviewed: DocumentApproval):
    entry = DocumentApproval.model_validate(reviewed.model_dump())
    domain = lock_expected_domain(db, dataset, expected_epoch)
    _legacy_fixture_only(db, dataset)
    return _attest_locked(db, domain, entry)


def _attest_locked(db, domain, entry):
    p = entry.provenance
    lock_rows(db, Category, Category.id == str(entry.metadata.category_id), shared=True)
    if (
        p.dataset != domain.dataset
        or approved_document(db, entry) is None
        or not any(field.code == "verified_resolution" for field in entry.fields)
    ):
        raise ValueError("Verified resolution required")
    docs = lock_rows(
        db,
        HistoricalApprovalRevision,
        HistoricalApprovalRevision.domain_id == domain.id,
        HistoricalApprovalRevision.id == str(p.document_revision),
        HistoricalApprovalRevision.active_slot == 1,
    )
    if not docs or (
        docs[0].historical_id,
        docs[0].digest,
        docs[0].dataset_version,
        docs[0].policy_version,
    ) != (str(entry.historical_id), entry.sanitized_digest, p.dataset_version, p.policy_version):
        raise ValueError("Historical revision mismatch")
    previous = lock_rows(
        db,
        ResolutionAttestation,
        ResolutionAttestation.domain_id == domain.id,
        ResolutionAttestation.document_revision == docs[0].id,
        ResolutionAttestation.active_slot == 1,
    )
    if previous:
        _retire(db, previous[0])
    return _publish(
        db,
        domain,
        ResolutionAttestation(
            id=str(uuid4()),
            domain_id=domain.id,
            document_revision=docs[0].id,
            historical_id=docs[0].historical_id,
            digest=docs[0].digest,
            active_slot=1,
            status="approved",
        ),
    )


def revoke_revision(db, dataset, expected_epoch, model, revision_id: UUID):
    if model not in (QueryProjectionRevision, HistoricalApprovalRevision, ResolutionAttestation):
        raise ValueError("Unsupported revision type")
    domain = lock_expected_domain(db, dataset, expected_epoch)
    if model != QueryProjectionRevision:
        _legacy_fixture_only(db, dataset)
    return _revoke_locked(db, domain, model, revision_id)


def _revoke_locked(db, domain, model, revision_id):
    rows = lock_rows(
        db,
        model,
        model.domain_id == domain.id,
        model.id == str(revision_id),
        model.active_slot == 1,
    )
    if not rows:
        raise ValueError("Active revision unavailable")
    if model is HistoricalApprovalRevision:
        _withdraw_document(db, rows[0])
    else:
        _retire(db, rows[0])
    advance_domains(db, [domain])
    db.flush()
