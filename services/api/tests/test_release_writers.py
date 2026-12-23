"""Coordinated SQL writers on disposable SQLite and fictional local snapshots."""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_rag_pipeline import fixture_row, fixture_spec
from test_rag_retrieval import seed
from test_registration import confirm, make_preview

from app.models import (
    ActorAuthorizationVersion,
    Category,
    Department,
    HistoricalApprovalRevision,
    Permission,
    QueryProjectionRevision,
    ReleaseDomain,
    ReleaseGeneration,
    ResolutionAttestation,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.rag.generation_authority import record_generation
from app.rag.integrated import ApprovedQueryProjection
from app.rag.preprocessing import (
    ApprovalAuthority,
    ApprovalSnapshot,
    ApprovedField,
    DocumentApproval,
    content_digest,
    render_fields,
)
from app.rag.release_authority import (
    attest_resolution,
    publish_history,
    publish_projection,
    revoke_revision,
)
from app.rag.vector_store import LocalVectorStore
from app.services.release_locks import actor_version, lock_domains, lock_rows
from app.services.release_writers import (
    reassign_for_review,
    set_account_active,
    set_category_privacy,
    set_role_assignment,
    set_role_permission,
)


def epochs(db):
    return dict(db.execute(select(ReleaseDomain.dataset, ReleaseDomain.epoch)).all())


def test_authorization_atomicity_and_grants(auth_context):
    client, engine = auth_context
    citizen(client, "fictional-writer")
    with Session(engine, expire_on_commit=False) as db:
        with db.begin():
            actor = db.scalar(select(User))
            version = db.get(ActorAuthorizationVersion, actor.id)
            assert version.version == 1
            role = db.scalar(select(Role).where(Role.code == "citizen"))
            permission = db.scalar(
                select(Permission).where(Permission.code == "grievance.read_own")
            )
        with pytest.raises(RuntimeError), db.begin():
            set_account_active(db, actor.id, False)
            raise RuntimeError("fictional rollback")
        with db.begin():
            assert actor.is_active and version.version == 1
            set_account_active(db, actor.id, False)
            assert not actor.is_active and version.version == 2
        with db.begin():
            set_role_assignment(db, actor.id, role.id, None, granted=False)
            assert version.version == 3 and db.scalar(select(UserRole.id)) is None
        with db.begin():
            set_role_assignment(db, actor.id, role.id, None, granted=True)
            assert version.version == 4
        with db.begin():
            set_role_permission(db, role.id, permission.id, granted=False)
            assert set(epochs(db).values()) == {2}
            assert version.version == 5 and db.get(RolePermission, (role.id, permission.id)) is None
        with db.begin():
            set_role_permission(db, role.id, permission.id, granted=False)
            assert set(epochs(db).values()) == {2} and version.version == 5


def test_confirmation_and_scoped_grant_versions(auth_context):
    client, engine = auth_context
    owner = citizen(client, "fictional-confirmation")
    draft, token = make_preview(client, owner)
    with Session(engine) as db:
        assert set(epochs(db).values()) == {1}
    assert confirm(client, owner, draft, token).status_code == 200
    assert confirm(client, owner, draft, token).status_code == 200
    with Session(engine, expire_on_commit=False) as db:
        with db.begin():
            assert set(epochs(db).values()) == {2}
            department = Department(external_id="fixture", name="Fictional", source_payload={})
            db.add(department)
            actor = db.scalar(select(User))
            role = db.scalar(select(Role).where(Role.code == "officer"))
        with pytest.raises(ValueError, match="scope"), db.begin():
            set_role_assignment(db, actor.id, role.id, None, granted=True)
        for granted, version in [(True, 2), (True, 2), (False, 3)]:
            with db.begin():
                set_role_assignment(db, actor.id, role.id, department.id, granted=granted)
                assert db.get(ActorAuthorizationVersion, actor.id).version == version
                assert (
                    db.scalar(
                        select(UserRole.id).where(
                            UserRole.role_id == role.id, UserRole.department_id == department.id
                        )
                    )
                    is not None
                ) == granted
                assert set(epochs(db).values()) == {2}


def test_lock_protocol(auth_context):
    with Session(auth_context[1]) as db, db.begin():
        statements = []

        def capture(state):
            statements.append(str(state.statement.compile(dialect=postgresql.dialect())))

        event.listen(db, "do_orm_execute", capture)
        try:
            domains = lock_domains(
                db, reversed(("official_historical", "fictional_fixture")), shared=True
            )
            assert [d.id for d in domains] == sorted(d.id for d in domains)
            assert "ORDER BY rag_release_domains.id FOR SHARE" in statements[-1]
            lock_rows(db, Category)
            assert "ORDER BY categories.id FOR UPDATE" in statements[-1]
            with pytest.raises(ValueError, match="protocol order"):
                actor_version(db, str(uuid4()))
            with pytest.raises(ValueError, match="own root transaction"):
                lock_domains(db)
        finally:
            event.remove(db, "do_orm_execute", capture)


def test_projection_and_reassignment(auth_context):
    spec = fixture_spec()
    with Session(auth_context[1], expire_on_commit=False) as db:
        data = seed(db)
        row = data.grievance
        projection = ApprovedQueryProjection(
            grievance_id=UUID(row.id),
            grievance_version=row.version,
            policy_version=spec.policy_version,
            status="approved",
            sanitized_text="Fictional label",
            sanitized_digest=content_digest("Fictional label"),
        )
        with db.begin():
            first = publish_projection(db, spec.dataset, 1, projection)
        with db.begin():
            second = publish_projection(db, spec.dataset, 2, projection)
            assert db.get(QueryProjectionRevision, first).status == "revoked"
        with db.begin():
            revoke_revision(db, spec.dataset, 3, QueryProjectionRevision, UUID(second))
        with db.begin():
            reassign_for_review(db, row.id, 1, data.other, data.category.id)
            assert row.status == "routed" and row.version == 2 and row.human_review_required
            assert row.department_id == data.other
        with db.begin():
            set_category_privacy(db, data.category.id, sensitive=True, identity_hiding=True)
            assert data.category.is_sensitive and data.category.is_identity_hiding
            assert epochs(db) == {spec.dataset: 6, "official_historical": 3}
        with pytest.raises(ValueError, match="stale"), db.begin():
            publish_projection(db, spec.dataset, 6, projection)


def test_historical_writers_and_generation_replacement(auth_context, tmp_path):
    spec = fixture_spec()
    with Session(auth_context[1], expire_on_commit=False) as db:
        data = seed(db)
        row = fixture_row(spec, department=UUID(data.department), category=UUID(data.category.id))
        fields = (
            ApprovedField(code="issue_type", value="Fictional"),
            ApprovedField(code="verified_resolution", value="Fictional reviewed outcome"),
        )
        row = row.model_copy(
            update={
                "historical_id": UUID(data.history.id),
                "sanitized_digest": content_digest(render_fields(fields)),
            }
        )
        entry = DocumentApproval(
            historical_id=row.historical_id,
            metadata=row.metadata,
            provenance=row.provenance,
            fields=fields,
            sanitized_digest=row.sanitized_digest,
            status="approved",
        )
        snapshot = ApprovalSnapshot(
            dataset=spec.dataset,
            dataset_version=spec.dataset_version,
            policy_version=spec.policy_version,
            historical_ids=(row.historical_id,),
            complete=True,
            approvals=(entry,),
        )
        manifest = tmp_path / "fictional.json"
        manifest.write_text(snapshot.model_dump_json(), encoding="utf8")
        authority = ApprovalAuthority(manifest)
        store = LocalVectorStore(tmp_path)
        first = store.publish(
            spec,
            (row,),
            previous=None,
            revalidate=lambda: None,
            manifest_sha256=snapshot.manifest_digest(),
        )
        with pytest.raises(ValueError, match="roster mismatch"), db.begin():
            record_generation(db, store, authority, spec, first, expected_epoch=1, previous_id=None)
        with db.begin():
            document = publish_history(db, spec, 1, authority, row.historical_id)
        with db.begin():
            att = attest_resolution(db, spec.dataset, 2, entry)
        with db.begin():
            record_generation(db, store, authority, spec, first, expected_epoch=3, previous_id=None)
        second = store.publish(
            spec,
            (row,),
            previous=first,
            revalidate=lambda: None,
            manifest_sha256=snapshot.manifest_digest(),
        )
        with pytest.raises(ValueError, match="Stale"), db.begin():
            record_generation(
                db, store, authority, spec, second, expected_epoch=4, previous_id=None
            )
        with pytest.raises(ValueError, match="specification"), db.begin():
            record_generation(
                db,
                store,
                authority,
                spec.model_copy(update={"dataset": "official_historical"}),
                second,
                expected_epoch=1,
                previous_id=None,
            )
        with db.begin():
            record_generation(
                db, store, authority, spec, second, expected_epoch=4, previous_id=str(first.id)
            )
            assert db.get(ReleaseGeneration, str(first.id)).active_slot is None
            assert (tmp_path / first.id.hex).is_dir()
            assert {r.status for r in db.scalars(select(ReleaseDomain))} == {"disabled"}
        with db.begin():
            revoke_revision(db, spec.dataset, 5, ResolutionAttestation, UUID(att))
        with db.begin():
            next_att = attest_resolution(db, spec.dataset, 6, entry)
        with db.begin():
            revoke_revision(db, spec.dataset, 7, HistoricalApprovalRevision, UUID(document))
            assert db.get(ResolutionAttestation, next_att).status == "revoked"
            assert db.get(HistoricalApprovalRevision, document).digest == row.sanitized_digest
