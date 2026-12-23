"""Storage regressions with fictional vectors and isolated generation roots."""

import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from multiprocessing import get_context
from uuid import UUID, uuid4

import pytest
from test_rag_pipeline import fixture_row, fixture_spec, query_for

from app.rag.contracts import RAGError
from app.rag.sqlite_storage import FLOATS, SQLiteGenerationStorage
from app.rag.vector_store import LocalVectorStore


def _restart(root, spec, query, result):
    store = LocalVectorStore(root, SQLiteGenerationStorage("stdlib"))
    selection = store.search_published(spec, query)
    result.send(
        (
            selection.generation.id,
            [hit.historical_id for hit in selection.hits],
            sorted(
                set(sys.modules)
                & {"torch", "transformers", "chromadb", "orjson", "onnxruntime", "numpy"}
            ),
        )
    )
    result.close()


def _publish(store, spec, rows):
    return store.publish(spec, rows, previous=None, revalidate=lambda: None)


@pytest.mark.parametrize("scorer", ["stdlib", "numpy"])
def test_filtered_exact_search(tmp_path, scorer):
    if scorer == "numpy":
        pytest.importorskip("numpy")
    store = LocalVectorStore(tmp_path, SQLiteGenerationStorage(scorer))
    spec = fixture_spec()
    row = fixture_row(spec)

    def sample(key, x, y, **extra):
        return row.model_copy(
            update={"historical_id": UUID(int=key), "embedding": (x, y) + (0.0,) * 382, **extra}
        )

    other = row.metadata.model_copy(update={"category_id": uuid4()})
    foreign = row.metadata.model_copy(update={"department_id": uuid4()})
    rows = (
        sample(2, 1, 0),
        sample(1, 1, 0),
        sample(3, 1, 0.0001),
        sample(4, 0, 1),
        sample(5, -1, 0),
        sample(6, 1, 0, metadata=other),
        sample(7, 1, 0, metadata=foreign),
    )
    gen = _publish(store, spec, rows)
    query = query_for(row)
    hits = store.search_published(spec, query).hits
    assert [h.historical_id.int for h in hits] == [1, 2, 3, 4, 5]
    assert [h.similarity for h in hits] == pytest.approx(
        [1, 1, 0.999999995, 0, -1], abs=1e-12, rel=0
    )
    query = query.model_copy(
        update={"filters": query.filters.model_copy(update={"category_id": None}), "top_k": 50}
    )
    assert [h.historical_id.int for h in store.search_published(spec, query).hits] == [
        1,
        2,
        6,
        3,
        4,
        5,
    ]
    with closing(sqlite3.connect(tmp_path / gen.id.hex / "vectors.sqlite")) as db:
        assert db.execute("SELECT DISTINCT length(vector) FROM vectors").fetchall() == [(1536,)]
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)


@pytest.mark.parametrize("fault", ["digest", "revision", "descriptor", "zero", "short", "nan"])
def test_corruption_denies_search(tmp_path, fault):
    store = LocalVectorStore(tmp_path, SQLiteGenerationStorage("stdlib"))
    spec = fixture_spec()
    row = fixture_row(spec)
    gen = _publish(store, spec, (row,))
    with closing(sqlite3.connect(tmp_path / gen.id.hex / "vectors.sqlite")) as db, db:
        db.execute("PRAGMA ignore_check_constraints=ON")
        if fault == "descriptor":
            db.execute(
                "UPDATE descriptor SET value=?",
                (gen.model_copy(update={"id": uuid4()}).model_dump_json(),),
            )
        elif fault == "digest":
            db.execute("UPDATE vectors SET digest=?", ("z" * 64,))
        elif fault == "revision":
            db.execute("UPDATE vectors SET revision='invalid'")
        else:
            value = {
                "zero": bytes(1536),
                "short": b"x",
                "nan": FLOATS.pack(float("nan"), *([0.0] * 383)),
            }
            db.execute("UPDATE vectors SET vector=?", (value[fault],))
    with pytest.raises(RAGError):
        store.search_published(spec, query_for(row))


@pytest.mark.parametrize("fault", ["duplicate", "zero", "dimension", "nonfinite"])
def test_invalid_build(tmp_path, fault):
    spec = fixture_spec()
    row = fixture_row(spec)
    rows = (
        (row, row)
        if fault == "duplicate"
        else (
            row.model_copy(
                update={
                    "embedding": {
                        "zero": (0.0,) * 384,
                        "dimension": (1.0,),
                        "nonfinite": (float("inf"),) * 384,
                    }[fault]
                }
            ),
        )
    )
    store = LocalVectorStore(tmp_path, SQLiteGenerationStorage("stdlib"))
    with pytest.raises(RAGError):
        _publish(store, spec, rows)
    assert store.current() is None


def test_independent_process_reopens_database(tmp_path):
    spec = fixture_spec()
    row = fixture_row(spec)
    store = LocalVectorStore(tmp_path, SQLiteGenerationStorage("stdlib"))
    gen = _publish(store, spec, (row,))
    ctx = get_context("spawn")
    recv, send = ctx.Pipe(duplex=False)
    worker = ctx.Process(target=_restart, args=(tmp_path, spec, query_for(row), send))
    worker.start()
    send.close()
    try:
        assert recv.poll(30)
        assert recv.recv() == (gen.id, [row.historical_id], [])
    finally:
        recv.close()
        worker.join(30)
    assert worker.exitcode == 0


@pytest.mark.skipif(os.name != "nt", reason="Windows NTFS junction")
def test_junction_generation_root_rejected(tmp_path):
    target = tmp_path / "fictional-target"
    target.mkdir()
    link = tmp_path / "junction"
    subprocess.run(
        ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
        check=True,
        capture_output=True,
    )
    with pytest.raises(ValueError, match="Unsafe"):
        LocalVectorStore(link, SQLiteGenerationStorage("stdlib"))


def test_extreme_magnitudes_survive_float32_roundtrip(tmp_path):
    spec = fixture_spec()
    row = fixture_row(spec).model_copy(update={"embedding": (1e308, 1e308) + (0.0,) * 382})
    store = LocalVectorStore(tmp_path, SQLiteGenerationStorage("stdlib"))
    _publish(store, spec, (row,))
    assert store.search_published(spec, query_for(row)).hits[0].similarity == pytest.approx(1.0)


def test_preferred_scorer_fails_closed_without_numpy(tmp_path, monkeypatch):
    import builtins

    original = builtins.__import__

    def without_numpy(name, *args, **kwargs):
        if name == "numpy":
            raise ModuleNotFoundError("numpy")
        return original(name, *args, **kwargs)

    spec = fixture_spec()
    row = fixture_row(spec)
    store = LocalVectorStore(tmp_path)
    _publish(store, spec, (row,))
    monkeypatch.setattr(builtins, "__import__", without_numpy)
    with pytest.raises(RAGError, match="adapter_unavailable"):
        store.search_published(spec, query_for(row))


def _exit_before_publication(root, spec, row, previous, ready, release):
    store = LocalVectorStore(root, SQLiteGenerationStorage("stdlib"))

    def checkpoint():
        ready.set()
        if not release.wait(30):
            raise TimeoutError("Fictional publication checkpoint timed out")
        os._exit(17)  # Exit only this disposable worker while it owns the lock.

    store.publish(spec, (row,), previous=previous, revalidate=checkpoint)


def test_process_interruption_and_writer_exclusion(tmp_path):
    ctx = get_context("spawn")
    ready, release = ctx.Event(), ctx.Event()
    spec = fixture_spec()
    old, new = fixture_row(spec), fixture_row(spec)
    store = LocalVectorStore(tmp_path, SQLiteGenerationStorage("stdlib"))
    first = _publish(store, spec, (old,))
    worker = ctx.Process(
        target=_exit_before_publication, args=(tmp_path, spec, new, first, ready, release)
    )
    worker.start()
    try:
        assert ready.wait(30)
        with pytest.raises(RAGError, match="adapter_unavailable"):
            store.publish(spec, (), previous=first, revalidate=lambda: None)
        assert store.search_published(spec, query_for(old)).generation == first
    finally:
        release.set()
        worker.join(30)
    assert worker.exitcode == 17
    assert store.current() == first
    new_generation = store.publish(spec, (new,), previous=first, revalidate=lambda: None)
    assert store.search_published(spec, query_for(new)).generation == new_generation


def test_explicit_empty_roster(auth_context, tmp_path):
    from pydantic import ValidationError
    from sqlalchemy.orm import Session

    from app.rag.embeddings import E5Embedder
    from app.rag.indexer import rebuild
    from app.rag.preprocessing import ApprovalAuthority, ApprovalSnapshot

    spec = fixture_spec()
    fields = dict(
        dataset=spec.dataset,
        dataset_version=spec.dataset_version,
        policy_version=spec.policy_version,
        historical_ids=(),
        complete=True,
    )
    with pytest.raises(ValidationError):
        ApprovalSnapshot(**fields)
    snapshot = ApprovalSnapshot(**fields, intentionally_empty=True)
    path = tmp_path / "fixture-manifest.json"
    path.write_text(snapshot.model_dump_json(), encoding="utf8")
    store = LocalVectorStore(tmp_path, SQLiteGenerationStorage("stdlib"))
    with Session(auth_context[1]) as session:
        generation = rebuild(
            session,
            spec,
            ApprovalAuthority(path),
            E5Embedder(lambda _: pytest.fail("unexpected embedding")),
            store,
            previous=None,
        )
    assert generation.count == 0
    assert store.search_published(spec, query_for(fixture_row(spec))).hits == ()


def test_mixed_query_parity_across_batches(tmp_path):
    import random

    pytest.importorskip("numpy")
    rng = random.Random(563)
    spec = fixture_spec()
    row = fixture_row(spec)

    def vector():
        return tuple(rng.uniform(-2.0, 2.0) for _ in range(384))

    rows = tuple(
        row.model_copy(update={"historical_id": UUID(int=i + 1), "embedding": vector()})
        for i in range(257)
    )
    reference = LocalVectorStore(tmp_path, SQLiteGenerationStorage("stdlib"))
    _publish(reference, spec, rows)
    accelerated = LocalVectorStore(tmp_path)
    for _ in range(3):
        query = query_for(row).model_copy(update={"top_k": 50, "embedding": vector()})
        a, b = (store.search_published(spec, query) for store in (reference, accelerated))
        assert a.generation == b.generation
        assert [h.historical_id for h in a.hits] == [h.historical_id for h in b.hits]
        assert [h.similarity for h in b.hits] == pytest.approx(
            [h.similarity for h in a.hits], abs=1e-12, rel=0
        )
