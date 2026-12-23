"""Fictional imports, policy changes and retained release evidence in disposable SQLite."""

from dataclasses import replace
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from test_clarification_migration import runner
from test_dataset_importer import counts
from test_dataset_importer import fictional as fictional
from test_rag_finalization import case as case
from test_rag_finalization import run

from app.core.errors import DomainError
from app.models import (
    Category,
    Department,
    HistoricalApprovalRevision,
    ReceiptEvidence,
    ReleaseDomain,
    ReleaseReceipt,
)
from app.models.core import CategoryPolicyWrite
from app.models.rag_release import GenerationIntegrity
from app.services import release_writers
from app.services.dataset_importer import OfficialDatasetImporter
from app.services.privacy import load_category_policy


def epochs(db):
    return dict(db.execute(select(ReleaseDomain.dataset, ReleaseDomain.epoch)).all())


@pytest.mark.parametrize("external", ["C1", "C2"])
def test_stricter_policy_survives_verified_noop(fictional, external):
    db, paths, data, _ = fictional
    batch = OfficialDatasetImporter(db, paths)
    assert all(item.imported for item in batch.import_all())
    with db.begin():
        category = db.scalar(select(Category).where(Category.external_id == external))
        key = category.id
        original = next(
            r for r in data["grievance_category_master"] if r["category_id"] == external
        )
        assert category.source_payload == original
        before = epochs(db)
    with db.begin():
        release_writers.set_category_privacy(db, key, sensitive=True, identity_hiding=True)
    with db.begin():
        release_writers.set_category_privacy(db, key, sensitive=True, identity_hiding=True)
    assert all(not item.imported for item in batch.import_all())
    assert counts(db) == (2, 2, 2, 3, 0)
    assert epochs(db) == {k: v + 1 for k, v in before.items()}
    assert (category.is_sensitive, category.is_identity_hiding) == (True, True)
    assert category.source_payload == original
    assert not load_category_policy(db, key)[0].external_processing_allowed


@pytest.mark.parametrize(
    "fault",
    [
        "original_flag",
        "missing_payload",
        "relationship",
        "direct",
        "after_write",
        "malformed",
        "checksum",
    ],
)
def test_unverifiable_provenance_or_policy_denied(fictional, fault):
    db, paths, _, _ = fictional
    batch = OfficialDatasetImporter(db, paths)
    batch.import_all()
    with db.begin():
        cat = db.scalar(select(Category).where(Category.external_id == "C1"))
        key = cat.id
    if fault == "after_write":
        with db.begin():
            release_writers.set_category_privacy(db, key, sensitive=True, identity_hiding=True)
    with db.begin():
        before = epochs(db)
        if fault == "original_flag":
            cat.source_payload = {**cat.source_payload, "sensitive": "true"}
        elif fault == "missing_payload":
            cat.source_payload = {}
        elif fault == "relationship":
            cat.department = db.scalar(select(Department).where(Department.external_id == "D2"))
        elif fault == "checksum":
            db.execute(
                text(
                    "UPDATE dataset_import_runs SET checksum=:bad WHERE dataset_name='department_directory'"
                ),
                {"bad": "0" * 64},
            )
        else:
            db.execute(
                text("UPDATE categories SET is_identity_hiding=:bad WHERE id=:id"),
                {"bad": 2 if fault == "malformed" else 0, "id": key},
            )
    with pytest.raises(DomainError) as err:
        batch.import_all()
    assert err.value.code == (
        "dataset_changed" if fault == "checksum" else "dataset_integrity_mismatch"
    )
    assert epochs(db) == before
    assert counts(db) == (2, 2, 2, 3, 0)


def test_policy_and_source_writes_rollback(fictional, monkeypatch):
    from app.services import dataset_importer

    db, paths, _, _ = fictional
    batch = OfficialDatasetImporter(db, paths)

    def fail_after_epochs(db, domains):
        original(db, domains)
        raise RuntimeError("fictional failure")

    original = release_writers.advance_domains
    with monkeypatch.context() as patch:
        patch.setattr(dataset_importer, "advance_domains", fail_after_epochs)
        with pytest.raises(RuntimeError, match="fictional failure"):
            batch.import_all()
    with db.begin():
        assert counts(db) == (0, 0, 0, 0, 0)
        assert set(epochs(db).values()) == {1}
    batch.import_all()
    with db.begin():
        key = db.scalar(select(Category.id).where(Category.external_id == "C1"))
    monkeypatch.setattr(release_writers, "advance_domains", fail_after_epochs)
    with pytest.raises(RuntimeError, match="fictional failure"), db.begin():
        release_writers.set_category_privacy(db, key, sensitive=True, identity_hiding=True)
    assert not db.get(Category, key).is_sensitive
    assert db.get(CategoryPolicyWrite, key) is None
    assert set(epochs(db).values()) == {2}


def test_migration_preserves_legacy_data_and_requires_review(fictional, tmp_path):
    db, paths, _, _ = fictional
    batch = OfficialDatasetImporter(db, paths)
    batch.import_all()
    migrate, engine = runner(tmp_path / "fixture.sqlite")
    migrate("downgrade", "b3c742a8d190")
    with engine.begin() as conn:
        conn.execute(text("UPDATE categories SET is_sensitive=true WHERE external_id='C1'"))
    migrate("upgrade", "head")
    migrate("check")
    with pytest.raises(DomainError, match="manual review"):
        batch.import_all()
    with db.begin():
        cat = db.scalar(select(Category).where(Category.external_id == "C1"))
        assert cat.source_payload["sensitive"] == "false" and cat.is_sensitive
        assert db.get(CategoryPolicyWrite, cat.id) is None
    with db.begin():
        release_writers.set_category_privacy(db, cat.id, sensitive=True, identity_hiding=False)
    assert (
        "Retained category policy writes" in migrate("downgrade", "b3c742a8d190", expected=1).stderr
    )
    assert all(not item.imported for item in batch.import_all())
    engine.dispose()


def test_receipt_seal_and_approval_survive_import_migration_and_policy(case, fictional, tmp_path):
    _, paths, _, _ = fictional
    assert run(case).status == "advisory"
    receipt_id = str(case.request.id)
    generation_id = str(case.generation.id)
    migrate, engine = runner(tmp_path / "fictional-auth.sqlite")
    with case.sessions() as db:

        def retained():
            receipt = db.get(ReleaseReceipt, receipt_id)
            seal = db.get(GenerationIntegrity, generation_id)
            return (
                receipt.audit_event_id,
                receipt.generation_id,
                seal.artifact_sha256,
                tuple(
                    db.execute(
                        select(ReceiptEvidence.position, ReceiptEvidence.digest)
                        .where(ReceiptEvidence.decision_id == receipt_id)
                        .order_by(ReceiptEvidence.position)
                    )
                ),
                tuple(
                    db.execute(
                        select(
                            HistoricalApprovalRevision.id, HistoricalApprovalRevision.status
                        ).order_by(HistoricalApprovalRevision.id)
                    )
                ),
            )

        with db.begin():
            before = retained()
        migrate("downgrade", "b3c742a8d190")
        migrate("upgrade", "head")
        db.expire_all()
        with db.begin():
            assert retained() == before
        batch = OfficialDatasetImporter(db, paths)
        batch.import_all()
        with db.begin():
            release_writers.set_category_privacy(
                db, case.data.category.id, sensitive=True, identity_hiding=True
            )
        with db.begin():
            previous = epochs(db)
        assert all(not item.imported for item in batch.import_all())
        assert epochs(db) == previous and retained() == before
    case.request = replace(case.request, id=uuid4())
    with pytest.raises(DomainError) as denied:
        run(case)
    assert denied.value.status_code == 404
    engine.dispose()


def test_repeated_coordinated_changes_and_cached_session(fictional):
    from sqlalchemy.orm import Session

    db, paths, _, _ = fictional
    db.expire_on_commit = False
    batch = OfficialDatasetImporter(db, paths)
    batch.import_all()
    with db.begin():
        cached = db.scalar(select(Category).where(Category.external_id == "C1"))
        initial = epochs(db)
    for flags in ((True, True), (True, False)):
        with Session(db.get_bind()) as writer, writer.begin():
            release_writers.set_category_privacy(
                writer, cached.id, sensitive=flags[0], identity_hiding=flags[1]
            )
        assert all(not result.imported for result in batch.import_all())
        assert (cached.is_sensitive, cached.is_identity_hiding) == flags
    with db.begin():
        assert epochs(db) == {k: v + 2 for k, v in initial.items()}
    with Session(db.get_bind()) as other, other.begin():
        other.get(Category, cached.id).source_payload = {}
    with pytest.raises(DomainError, match="manual review"):
        batch.import_all()
