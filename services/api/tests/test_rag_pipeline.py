"""Fictional dependency-independent pipeline tests. No ML package is loaded."""

import json
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from threading import Event
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from app.rag.contracts import (
    ApprovedMetadata,
    IndexSpec,
    MetadataFilter,
    RAGError,
    SourceProvenance,
    VectorQuery,
)
from app.rag.embeddings import MODEL, Artifact, E5Embedder, ModelArtifacts
from app.rag.indexer import rebuild
from app.rag.integrated import ApprovedQueryProjection, IntegratedRecommendations
from app.rag.preprocessing import (
    ApprovalAuthority,
    ApprovalSnapshot,
    ApprovedField,
    DocumentApproval,
    approved_document,
    content_digest,
    render_fields,
)
from app.rag.sqlite_storage import SQLiteGenerationStorage
from app.rag.storage_paths import safe_path
from app.rag.vector_store import ChromaStorage, LocalVectorStore, SealedHit, VectorRow, _writer


class FixtureStorage:
    def build(self, path, rows):
        (path / "fixture.json").write_text(
            json.dumps([row.model_dump(mode="json") for row in rows]), encoding="utf-8"
        )

    def search(self, path, query):
        rows = [
            VectorRow.model_validate_json(json.dumps(item))
            for item in json.loads((path / "fixture.json").read_text(encoding="utf-8"))
        ]
        return tuple(
            SealedHit(
                historical_id=row.historical_id,
                metadata=row.metadata,
                provenance=row.provenance,
                sanitized_digest=row.sanitized_digest,
                similarity=1.0,
            )
            for row in rows
            if row.metadata.department_id == query.filters.department_id
            and (
                query.filters.category_id is None
                or row.metadata.category_id == query.filters.category_id
            )
        )[: query.top_k]


def fixture_spec():
    return IndexSpec(
        index_version="fixture",
        model=MODEL,
        dataset="fictional_fixture",
        dataset_version="fixture-batch",
        policy_version="fixture-policy",
    )


def fixture_row(spec, *, department=None, category=None):
    return VectorRow(
        historical_id=uuid4(),
        metadata=ApprovedMetadata(
            category_id=category or uuid4(),
            department_id=department or uuid4(),
        ),
        provenance=SourceProvenance(
            dataset=spec.dataset,
            dataset_version=spec.dataset_version,
            document_revision=uuid4(),
            policy_version=spec.policy_version,
        ),
        sanitized_digest=content_digest("Fictional projection"),
        embedding=(1.0,) + (0.0,) * 383,
    )


def query_for(row):
    return VectorQuery(
        embedding=row.embedding,
        filters=MetadataFilter(
            department_id=row.metadata.department_id,
            category_id=row.metadata.category_id,
        ),
        top_k=5,
    )


def test_embeddings_apply_prefixes_once_and_preserve_fixture_order():
    received = []

    def encode(texts):
        received.extend(texts)
        return [(float(i + 1),) + (0.0,) * 383 for i, _ in enumerate(texts)]

    model = E5Embedder(encode)
    assert model.embed_query("पाणी")[0] == 1.0
    assert [row[0] for row in model.embed_passages(("पानी", "Water"))] == [1.0, 2.0]
    assert received == ["query: पाणी", "passage: पानी", "passage: Water"]
    assert type(model.embed_query("water")[0]) is float
    with pytest.raises(RAGError, match="invalid_input"):
        model.embed_query("query: water")
    with pytest.raises(RAGError, match="invalid_input"):
        model.embed_passages(("water",) * 17)


@pytest.mark.parametrize("value", [True, "1", 2j, float("nan"), float("inf"), 0.0])
def test_embedding_bad_scalar_or_zero_rejected(value):
    with pytest.raises(RAGError, match="invalid_adapter_output"):
        E5Embedder(lambda _texts: [(value,) + (0.0,) * 383]).embed_query("fixture")


def test_embedding_array_scalar_conversion_and_shape_errors():
    class FixtureArray:
        def tolist(self):
            return [[1] + [0] * 383]

    assert type(E5Embedder(lambda _: FixtureArray()).embed_query("fixture")[0]) is float
    for malformed in (((),), (), [(1.0,)]):
        with pytest.raises(RAGError, match="invalid_adapter_output"):
            E5Embedder(lambda _, malformed=malformed: malformed).embed_query("fixture")


def test_model_integrity_checks_before_optional_imports(tmp_path):
    for name in ("config.json", "tokenizer.json", "model.safetensors"):
        (tmp_path / name).write_text("fictional", encoding="utf-8")
    manifest = ModelArtifacts(
        revision=MODEL.model_revision,
        files=tuple(
            Artifact(name=path.name, sha256=content_digest("different"))
            for path in tmp_path.iterdir()
        ),
    )
    with pytest.raises(RAGError, match="adapter_unavailable"):
        E5Embedder.from_local(tmp_path, manifest)


@pytest.mark.parametrize("storage", [FixtureStorage(), SQLiteGenerationStorage("stdlib")])
def test_publication_preserves_previous_snapshot_and_restarts(tmp_path, storage):
    spec = fixture_spec()
    old = fixture_row(spec)
    new = fixture_row(
        spec, department=old.metadata.department_id, category=old.metadata.category_id
    )
    store = LocalVectorStore(tmp_path, storage)

    def fail():
        raise RuntimeError("fixture interrupted just before publication")

    with pytest.raises(RAGError):
        store.publish(spec, (old,), previous=None, revalidate=fail)
    assert store.health().status == "not_ready"
    first = store.publish(spec, (old,), previous=None, revalidate=lambda: None)
    with pytest.raises(RAGError):
        store.publish(spec, (new,), previous=first, revalidate=fail)
    assert store.current() == first
    second = store.publish(spec, (new,), previous=first, revalidate=lambda: None)
    with pytest.raises(RAGError, match="incompatible_index"):
        store.publish(spec, (old,), previous=first, revalidate=lambda: None)
    restarted = LocalVectorStore(tmp_path, storage)
    result = restarted.search_published(spec, query_for(old))
    assert result.generation == second
    assert [hit.historical_id for hit in result.hits] == [new.historical_id]
    assert (tmp_path / first.id.hex).is_dir()
    assert len([path for path in tmp_path.iterdir() if path.is_dir()]) == 4


@pytest.mark.parametrize("storage", [FixtureStorage(), SQLiteGenerationStorage("stdlib")])
def test_reader_sees_old_until_complete_generation_published(tmp_path, storage):
    spec = fixture_spec()
    row = fixture_row(spec)
    store = LocalVectorStore(tmp_path, storage)
    first = store.publish(spec, (row,), previous=None, revalidate=lambda: None)
    staged, ready = Event(), Event()

    def checkpoint():
        staged.set()
        assert ready.wait(10)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(store.publish, spec, (), previous=first, revalidate=checkpoint)
        try:
            assert staged.wait(10)
            result = store.search_published(spec, query_for(row))
            assert result.generation == first and result.hits
        finally:
            ready.set()
        assert future.result(timeout=10).count == 0

    assert store.search_published(spec, query_for(row)).hits == ()


def _lock_process(path, held, release):
    with _writer(path):
        held.set()
        release.wait(15)


def test_spawned_writer_excludes_second_process(tmp_path):
    ctx = get_context("spawn")
    held, release = ctx.Event(), ctx.Event()
    lock = tmp_path / "writer.lock"
    process = ctx.Process(target=_lock_process, args=(lock, held, release))
    process.start()
    try:
        assert held.wait(12)
        with pytest.raises(RAGError, match="adapter_unavailable"), _writer(lock):
            pytest.fail("Second process acquired the active writer lock")
    finally:
        release.set()
        process.join(timeout=12)
    assert process.exitcode == 0
    with _writer(lock):
        pass


def test_corrupt_pointer_and_unsafe_path(tmp_path):
    pointer = tmp_path / "active.json"
    pointer.write_text('{"id": "../elsewhere"}', encoding="utf-8")
    assert LocalVectorStore(tmp_path, FixtureStorage()).health().status == "unavailable"
    with pytest.raises(ValueError):
        safe_path(tmp_path / ".." / tmp_path.name)


def test_symlink_rejected_where_supported(tmp_path):
    pointer = tmp_path / "fixture.txt"
    pointer.touch()
    link = tmp_path / "fictional-link"
    try:
        link.symlink_to(pointer)
    except OSError:
        pytest.skip("Symlink creation unavailable in this Windows session")
    with pytest.raises(ValueError):
        safe_path(link)


def test_windows_reparse_point_rejected(tmp_path, monkeypatch):
    import stat
    from types import SimpleNamespace

    path = tmp_path / "fixture.txt"
    path.touch()
    original = Path.lstat

    def lstat(candidate):
        if candidate == path:
            return SimpleNamespace(
                st_mode=stat.S_IFREG, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT
            )
        return original(candidate)

    monkeypatch.setattr(Path, "lstat", lstat)
    with pytest.raises(ValueError, match="Unsafe filesystem path"):
        safe_path(path)


@pytest.mark.parametrize("fault", [None, "bad_scope", "duplicate_id", "bad_distance"])
def test_chroma_calls_vectors_only_with_no_default_embedding(tmp_path, fault):
    spec = fixture_spec()
    row = fixture_row(spec)
    records = {}

    class Collection:
        def count(self):
            return len(records) + (fault == "duplicate_id" and getattr(self, "reading", False))

        def upsert(self, *, ids, embeddings, metadatas):
            records.update(zip(ids, zip(embeddings, metadatas, strict=True), strict=True))

        def query(self, *, query_embeddings, where, n_results, include):
            assert query_embeddings == [list(row.embedding)]
            assert where == {
                "$and": [
                    {"department_id": str(row.metadata.department_id)},
                    {"category_id": str(row.metadata.category_id)},
                ]
            }
            assert n_results == 1 + (fault == "duplicate_id")
            assert include == ["metadatas", "distances"]
            keys = list(records)
            metadata = [item[1].copy() for item in records.values()]
            distances = [0.25]
            if fault == "duplicate_id":
                keys *= 2
                metadata *= 2
                distances *= 2
            if fault == "bad_scope":
                metadata[0]["department_id"] = str(uuid4())
            if fault == "bad_distance":
                distances[0] = float("nan")
            return {"ids": [keys], "metadatas": [metadata], "distances": [distances]}

    class Client:
        def create_collection(self, _name, *, embedding_function, configuration):
            assert embedding_function is None
            assert configuration == {"hnsw": {"space": "cosine"}}
            return Collection()

        def get_collection(self, _name, *, embedding_function):
            assert embedding_function is None
            collection = Collection()
            collection.reading = True
            return collection

    store = LocalVectorStore(tmp_path, ChromaStorage(lambda _: Client()))
    generation = store.publish(spec, (row,), previous=None, revalidate=lambda: None)
    if fault:
        with pytest.raises(RAGError, match="invalid_adapter_output"):
            store.search_published(spec, query_for(row))
        return
    result = store.search_published(spec, query_for(row))
    assert result.generation == generation
    assert result.hits[0].similarity == 0.75


@pytest.mark.parametrize("storage", [FixtureStorage(), SQLiteGenerationStorage("stdlib")])
def test_fictional_approval_revocation_and_partial_snapshot(
    auth_context, tmp_path, monkeypatch, storage
):
    from test_rag_retrieval import seed

    _, engine = auth_context
    spec = fixture_spec()
    with Session(engine, expire_on_commit=False) as db:
        data = seed(db)
        row = fixture_row(spec, department=UUID(data.department), category=UUID(data.category.id))
        fields = (
            ApprovedField(code="sanitized_summary", value="काल्पनिक पाणी समस्या"),
            ApprovedField(code="verified_resolution", value="Fictional reviewed resolution"),
        )
        approval = DocumentApproval(
            historical_id=UUID(data.history.id),
            metadata=row.metadata,
            provenance=row.provenance,
            fields=fields,
            sanitized_digest=content_digest(render_fields(fields)),
            status="approved",
        )
        snapshot = ApprovalSnapshot(
            dataset=spec.dataset,
            dataset_version=spec.dataset_version,
            policy_version=spec.policy_version,
            historical_ids=(approval.historical_id,),
            complete=True,
            approvals=(approval,),
        )
        path = tmp_path / "approvals.json"
        path.write_text(
            snapshot.model_copy(update={"complete": False}).model_dump_json(), encoding="utf-8"
        )
        authority = ApprovalAuthority(path)
        index_root = tmp_path / "store"
        index_root.mkdir()
        store = LocalVectorStore(index_root, storage)
        embedder = E5Embedder(lambda texts: [row.embedding for _ in texts])
        with pytest.raises(RAGError):
            rebuild(db, spec, authority, embedder, store, previous=None)
        assert store.current() is None

        path.write_text(snapshot.model_dump_json(), encoding="utf-8")
        assert approved_document(db, approval).approved_text == render_fields(fields)
        data.category.is_identity_hiding = None
        db.flush()
        assert approved_document(db, approval) is None
        data.category.is_identity_hiding = True
        db.flush()
        assert approved_document(db, approval) is None
        data.category.is_identity_hiding = False
        db.flush()
        build = rebuild(db, spec, authority, embedder, store, previous=None)
        assert build.count == 1
        text = "Fictional sanitized projection"
        projection = ApprovedQueryProjection(
            grievance_id=UUID(data.grievance.id),
            grievance_version=data.grievance.version,
            policy_version=spec.policy_version,
            status="approved",
            sanitized_text=text,
            sanitized_digest=content_digest(text),
        )
        integrated = IntegratedRecommendations(
            spec, embedder, store, authority, lambda _: projection
        )
        result = integrated.run(
            db, data.officer.id, projection.grievance_id, 1, fictional_test=True
        )
        assert result.supporting_ids == (approval.historical_id,)
        assert result.human_review_required is True

        original_search = store.search_published
        with monkeypatch.context() as patch:

            def search_then_change_generation(*args):
                searched = original_search(*args)
                patch.setattr(store, "current", lambda: None)
                return searched

            patch.setattr(store, "search_published", search_then_change_generation)
            unavailable = integrated.run(
                db, data.officer.id, projection.grievance_id, 1, fictional_test=True
            )
            assert (unavailable.status, unavailable.error) == ("unavailable", "incompatible_index")

        changed = approval.model_copy(
            update={
                "provenance": approval.provenance.model_copy(update={"document_revision": uuid4()})
            }
        )
        path.write_text(
            snapshot.model_copy(update={"approvals": (changed,)}).model_dump_json(),
            encoding="utf-8",
        )
        assert (
            integrated.run(
                db, data.officer.id, projection.grievance_id, 1, fictional_test=True
            ).status
            == "insufficient_evidence"
        )

        revoked = approval.model_copy(update={"status": "revoked"})
        path.write_text(
            snapshot.model_copy(update={"approvals": (revoked,)}).model_dump_json(),
            encoding="utf-8",
        )
        result = integrated.run(
            db, data.officer.id, projection.grievance_id, 1, fictional_test=True
        )
        assert result.status == "insufficient_evidence" and not result.supporting_ids
        assert rebuild(db, spec, authority, embedder, store, previous=build).count == 0
        assert data.grievance.status == "routed" and data.grievance.version == 1


def test_approval_hash_alone_cannot_authorize_projection():
    from pydantic import ValidationError

    spec = fixture_spec()
    row = fixture_row(spec)
    with pytest.raises(ValidationError):
        DocumentApproval(
            historical_id=row.historical_id,
            metadata=row.metadata,
            provenance=row.provenance,
            fields=(ApprovedField(code="issue_type", value="Fictional complaint"),),
            sanitized_digest=row.sanitized_digest,
            status="approved",
        )
