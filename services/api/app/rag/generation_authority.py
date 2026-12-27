"""Record a staged immutable SQLite generation in the disabled database domain."""

from sqlalchemy import select

from app.models import HistoricalApprovalRevision, ReleaseGeneration
from app.models.rag_release import GenerationIntegrity
from app.rag.contracts import IndexSpec
from app.rag.preprocessing import ApprovalAuthority, reviewed_index_document, validate_snapshot
from app.rag.release_authority import lock_expected_domain
from app.rag.sqlite_storage import ARTIFACT_FORMAT, verified_database
from app.rag.vector_store import Generation, LocalVectorStore
from app.services.release_locks import advance_domains


def _staged_roster(store, generation):
    store.require_staged(generation)
    if store.current() != generation:
        raise ValueError("Staged marker mismatch")
    with verified_database(store.root / generation.id.hex, generation) as con:
        rows = con.execute(
            "SELECT id,department,category,revision,digest FROM vectors LIMIT ?",
            (generation.count + 1,),
        ).fetchall()
        if len(rows) != generation.count or len(set(rows)) != generation.count:
            raise ValueError("Staged roster mismatch")
        return set(rows)


def record_generation(
    db,
    store: LocalVectorStore,
    authority: ApprovalAuthority,
    spec: IndexSpec,
    staged: Generation,
    *,
    expected_epoch: int,
    previous_id: str | None,
):
    generation = Generation.model_validate(staged.model_dump())
    if generation.spec != spec:
        raise ValueError("Incompatible generation specification")
    roster = _staged_roster(store, generation)
    domain = lock_expected_domain(db, spec.dataset, expected_epoch)
    if domain.status != "disabled":
        raise ValueError("Only disabled-domain preparation is supported")
    active = db.scalar(
        select(ReleaseGeneration).where(
            ReleaseGeneration.domain_id == domain.id, ReleaseGeneration.active_slot == 1
        )
    )
    if (active.id if active else None) != previous_id or db.get(
        ReleaseGeneration, str(generation.id)
    ):
        raise ValueError("Stale or reused generation")
    snapshot = authority.current()
    if snapshot.manifest_digest() != generation.manifest_sha256:
        raise ValueError("Staged approval manifest mismatch")
    validate_snapshot(db, snapshot, spec)
    expected = {
        (
            str(entry.historical_id),
            str(entry.metadata.department_id),
            str(entry.metadata.category_id),
            str(entry.provenance.document_revision),
            entry.sanitized_digest,
        )
        for entry in snapshot.approvals
        if reviewed_index_document(db, entry) is not None
    }
    approvals = set(
        db.execute(
            select(
                HistoricalApprovalRevision.historical_id,
                HistoricalApprovalRevision.id,
                HistoricalApprovalRevision.digest,
            ).where(
                HistoricalApprovalRevision.domain_id == domain.id,
                HistoricalApprovalRevision.active_slot == 1,
                HistoricalApprovalRevision.dataset_version == spec.dataset_version,
                HistoricalApprovalRevision.policy_version == spec.policy_version,
            )
        ).tuples()
    )
    if roster != expected or approvals != {(r[0], r[3], r[4]) for r in expected}:
        raise ValueError("Generation approval roster mismatch")
    if active:
        active.active_slot = None
        db.flush()
    db.add(
        ReleaseGeneration(
            id=str(generation.id),
            domain_id=domain.id,
            active_slot=1,
            index_version=spec.index_version,
            contract_version=spec.contract_version,
            dataset_version=spec.dataset_version,
            policy_version=spec.policy_version,
            dimensions=spec.model.dimensions,
            model_id=spec.model.model_id,
            model_revision=spec.model.model_revision,
            row_count=generation.count,
        )
    )
    advance_domains(db, [domain])
    db.flush()
    db.add(
        GenerationIntegrity(
            generation_id=str(generation.id),
            artifact_format=ARTIFACT_FORMAT,
            artifact_sha256=generation.artifact_sha256,
            manifest_sha256=generation.manifest_sha256,
        )
    )
    db.flush()
