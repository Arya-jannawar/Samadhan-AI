"""Release integrity regressions using fictional documents in disposable databases."""

import json
import os
import sqlite3
from contextlib import closing
from hashlib import sha256
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_rag_finalization import case as case
from test_rag_finalization import run
from test_rag_pipeline import fixture_row, fixture_spec, query_for

from app.models import ReleaseReceipt
from app.models.rag_release import GenerationIntegrity
from app.rag import sqlite_storage
from app.rag.contracts import RAGError
from app.rag.sqlite_storage import FLOATS, SQLiteGenerationStorage
from app.rag.vector_store import Generation, LocalVectorStore


@pytest.mark.parametrize(
    "fault",
    [
        "vector",
        "vector_and_pointer",
        "corrupt",
        "missing",
        "replace",
        "model",
        "count",
        "roster",
        "manifest",
    ],
)
def test_failure_withholds_evidence_and_preserves_prior_receipt(case, fault):
    assert run(case).status == "advisory"
    prior = case.request.id
    from dataclasses import replace

    case.request = replace(case.request, id=uuid4())
    root = case.backend.store.root
    generation = case.generation
    path = root / generation.id.hex / "vectors.sqlite"
    pointer = root / "active.json"
    assert sha256(path.read_bytes()).hexdigest() == generation.artifact_sha256
    if fault in ("vector", "vector_and_pointer", "roster"):
        with closing(sqlite3.connect(path)) as db, db:
            if fault == "roster":
                db.execute("DELETE FROM vectors WHERE id=?", (str(case.ids[0]),))
            else:
                db.execute("UPDATE vectors SET vector=?", (FLOATS.pack(0, 1, *([0] * 382)),))
        if fault == "vector_and_pointer":
            desc = json.loads(pointer.read_bytes())
            desc["artifact_sha256"] = sha256(path.read_bytes()).hexdigest()
            pointer.write_text(json.dumps(desc))
    elif fault in ("model", "count"):
        for target in (pointer, path.parent / "generation.json"):
            desc = json.loads(target.read_bytes())
            if fault == "count":
                desc["count"] += 1
            else:
                desc["spec"]["model"]["model_revision"] = "fictional-changed"
            target.write_text(json.dumps(desc))
    elif fault == "manifest":
        manifest = root / "fictional.json"
        data = json.loads(manifest.read_bytes())
        data["historical_ids"].reverse()
        manifest.write_text(json.dumps(data))
    elif fault == "missing":
        path.unlink()
    elif fault == "replace":
        replacement = root / "other.sqlite"
        with closing(sqlite3.connect(replacement)) as db:
            db.execute("CREATE TABLE unrelated(id INTEGER)")
        os.replace(replacement, path)
    else:
        path.write_bytes(b"fictional corrupted database")
    result = run(case)
    assert result.status == "unavailable" and not result.supporting_ids
    with case.sessions() as db:
        assert db.get(ReleaseReceipt, str(prior)).generation_id == str(generation.id)
        assert (
            db.get(GenerationIntegrity, str(generation.id)).artifact_sha256
            == generation.artifact_sha256
        )


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE rag_generation_integrity SET artifact_sha256=manifest_sha256",
        "DELETE FROM rag_generation_integrity",
        "INSERT OR REPLACE INTO rag_generation_integrity SELECT * FROM rag_generation_integrity",
        "UPDATE rag_generations SET model_revision='other'",
    ],
)
def test_registered_seal_is_write_once(case, statement):
    with pytest.raises(IntegrityError), case.sessions.begin() as db:
        db.execute(text(statement))
    assert run(case).status == "advisory"


def test_search_scores_original_verified_bytes_after_replacement(tmp_path, monkeypatch):
    spec = fixture_spec()
    row = fixture_row(spec)
    store = LocalVectorStore(tmp_path, SQLiteGenerationStorage("stdlib"))
    gen = store.publish(spec, (row,), previous=None, revalidate=lambda: None)
    original = sqlite_storage.verified_bytes

    def swap(path, generation):
        image = original(path, generation)
        replacement = tmp_path / "bad.sqlite"
        replacement.write_bytes(b"changed")
        os.replace(replacement, path / "vectors.sqlite")
        return image

    monkeypatch.setattr(sqlite_storage, "verified_bytes", swap)
    assert (
        store.search_published(spec, query_for(row), trusted_sha256=gen.artifact_sha256)
        .hits[0]
        .historical_id
        == row.historical_id
    )
    with pytest.raises(RAGError):
        store.search_published(spec, query_for(row), trusted_sha256=gen.artifact_sha256)
    assert store.health().status == "unavailable"


def test_deterministic_build_and_interrupted_publication(tmp_path):
    spec = fixture_spec()
    rows = (fixture_row(spec), fixture_row(spec))
    backend = SQLiteGenerationStorage("stdlib")
    gen = Generation(id=uuid4(), spec=spec, count=2)
    digests = []
    for idx, ordered in enumerate((rows, rows[::-1])):
        dest = tmp_path / str(idx) / gen.id.hex
        dest.mkdir(parents=True)
        digests.append(backend.build_image(dest, gen, ordered))
    assert digests[0] == digests[1]
    store = LocalVectorStore(tmp_path, backend)
    prior = store.publish(spec, rows, previous=None, revalidate=lambda: None)

    def damage_stage():
        (staged,) = [p for p in tmp_path.glob("*/vectors.sqlite") if p.parent.name != prior.id.hex]
        staged.write_bytes(b"corrupt")

    with pytest.raises(RAGError):
        store.publish(spec, rows, previous=prior, revalidate=damage_stage)
    assert store.current() == prior
    with pytest.raises(ValueError, match="Trusted SQLite build"):
        LocalVectorStore(tmp_path, backend).require_staged(prior)


def test_migration_preserves_unsealed_history_and_refuses_seal_loss(tmp_path):
    from test_clarification_migration import runner

    migrate, engine = runner(tmp_path / "fictional-upgrade.sqlite")
    migrate("upgrade", "9da14f0cb681")
    key = str(uuid4())
    with engine.begin() as db:
        db.execute(
            text("""INSERT INTO rag_generations
            (id,domain_id,dataset_version,policy_version,model_id,index_version,
             contract_version,dimensions,row_count,model_revision,active_slot)
            SELECT :key,id,'fixture','fixture','fixture','fixture','1',384,0,'fixture',1
            FROM rag_release_domains WHERE dataset='fictional_fixture'"""),
            {"key": key},
        )
    migrate("upgrade", "head")
    with engine.begin() as db:
        assert db.scalar(text("SELECT id FROM rag_generations")) == key
        assert db.scalar(text("SELECT count(*) FROM rag_generation_integrity")) == 0
        db.execute(
            text(
                "INSERT INTO rag_generation_integrity VALUES (:key,'sqlite-f32le-v1',:digest,:digest)"
            ),
            {"key": key, "digest": "a" * 64},
        )
    assert (
        "Retained vector integrity records"
        in migrate("downgrade", "9da14f0cb681", expected=1).stderr
    )
    with engine.connect() as db:
        assert db.scalar(text("SELECT generation_id FROM rag_generation_integrity")) == key
    engine.dispose()
