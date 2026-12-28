"""Genuine E5 retrieval and duplicate checks over the owner's closed fictional roster."""

import hashlib
import json
import math
import tempfile
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path
from statistics import fmean
from time import perf_counter
from types import SimpleNamespace
from uuid import NAMESPACE_URL, uuid5

from pilot_languages import STATEMENTS

from app.rag.contracts import (
    ApprovedMetadata,
    IndexSpec,
    MetadataFilter,
    SourceProvenance,
    VectorQuery,
)
from app.rag.embeddings import MODEL, validate_vector
from app.rag.sqlite_storage import SQLiteGenerationStorage
from app.rag.storage_paths import safe_path
from app.rag.vector_store import LocalVectorStore, VectorRow
from app.schemas.duplicates import RankingPolicy
from app.services.duplicate_similarity import compare

CORPUS_DIGEST = "fcb11566f460a079fd6a05e3d076bb789487add5ed16b1ceba2a91ce61212ea0"
ROSTER_DIGEST = "4885741abc34953ab572cda53a59e9a5497f56b506f296da7584c4e0a73d4455"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def uid(text):
    return uuid5(NAMESPACE_URL, "urn:samadhan:engineering:e5:" + text)


def approved_corpus(path):
    raw = path.read_bytes()
    if digest(raw) != CORPUS_DIGEST:
        raise ValueError("Historical fixture changed")
    corpus = json.loads(raw)
    docs = {r[0]: r for r in corpus["docs"] if len(r) == 4}
    queries = {r[0]: r for r in corpus["queries"]}
    roster = {
        "passages": {k: r[3] for k, r in docs.items()},
        "queries": {k: r[3] for k, r in queries.items()},
        "incidents": STATEMENTS,
    }
    if digest(json.dumps(roster, sort_keys=True, ensure_ascii=False).encode()) != ROSTER_DIGEST:
        raise ValueError("Unapproved embedding roster")
    return docs, queries, roster


def retrieval(docs, queries, vec):
    spec = IndexSpec(
        index_version="semantic-pilot",
        model=MODEL,
        dataset="fictional_fixture",
        dataset_version="v1",
        policy_version="v1",
    )
    names = {uid(k): k for k in docs}
    rows = []
    for key, (_, dep, cat, text) in docs.items():
        rows.append(
            VectorRow(
                historical_id=uid(key),
                metadata=ApprovedMetadata(department_id=uid(dep), category_id=uid(cat)),
                provenance=SourceProvenance(
                    dataset=spec.dataset,
                    dataset_version="v1",
                    policy_version="v1",
                    document_revision=uid(key + "-revision"),
                ),
                embedding=vec["passages"][key],
                sanitized_digest=digest(text.encode()),
            )
        )
    ranks = []
    positive = []
    by_id = {r.historical_id: r for r in rows}
    with tempfile.TemporaryDirectory(prefix="samadhan-e5-fixture-") as folder:
        store = LocalVectorStore(Path(folder), SQLiteGenerationStorage("stdlib"))
        store.publish(spec, tuple(rows), previous=None, revalidate=lambda: None)
        for key, (_, dep, cat, _, gold) in queries.items():
            start = perf_counter()
            hits = store.search_published(
                spec,
                VectorQuery(
                    embedding=vec["queries"][key],
                    filters=MetadataFilter(department_id=uid(dep), category_id=uid(cat)),
                    top_k=3,
                ),
            ).hits
            ranked = []
            for hit in hits:
                # Conservative engineering floor. No claim of calibrated relevance.
                if hit.similarity < 0.85:
                    continue
                source = by_id[hit.historical_id]
                if (
                    hit.metadata.department_id != uid(dep)
                    or hit.metadata.category_id != uid(cat)
                    or hit.provenance != source.provenance
                    or hit.sanitized_digest != source.sanitized_digest
                ):
                    raise ValueError("Scoped source receipt mismatch")
                ranked.append(
                    dict(
                        source=names[hit.historical_id],
                        cosine=hit.similarity,
                        source_sha256=source.sanitized_digest,
                    )
                )
            ranks.append(dict(query=key, hits=ranked, search_ms=1000 * (perf_counter() - start)))
            relevant = set(gold).intersection(docs)
            if relevant:
                matches = [i for i, h in enumerate(ranked, 1) if h["source"] in relevant]
                positive.append(
                    (
                        len(matches) / 3,
                        len(matches) / len(relevant),
                        1 / min(matches) if matches else 0,
                    )
                )
    return dict(
        queries=ranks,
        positive_queries=len(positive),
        precision_at_3=fmean(p[0] for p in positive),
        recall_at_3=fmean(p[1] for p in positive),
        mrr_at_3=fmean(p[2] for p in positive),
        eligible_passages=len(docs),
        resolution_releases=0,
    )


def lexical_baseline(docs, queries):
    """Same feature extractor as the local sparse benchmark; same allowed rows and filters."""
    from app.services.catalog_advisory import features

    encoded = {k: features(row[3]) for k, row in docs.items()}
    scores = []
    for _, dep, cat, text, gold in queries.values():
        relevant = set(gold).intersection(docs)
        if not relevant:
            continue
        query = features(text)
        ranks = []
        for key, vector in encoded.items():
            if docs[key][1:3] != [dep, cat]:
                continue
            denom = math.hypot(*query.values()) * math.hypot(*vector.values())
            cosine = sum(v * vector.get(t, 0) for t, v in query.items()) / denom if denom else 0
            ranks.append((-cosine, key))
        hits = [i for i, (_, key) in enumerate(sorted(ranks)[:3], 1) if key in relevant]
        scores.append((len(hits) / 3, len(hits) / len(relevant), 1 / min(hits) if hits else 0))
    return dict(
        positive_queries=len(scores),
        precision_at_3=fmean(s[0] for s in scores),
        recall_at_3=fmean(s[1] for s in scores),
        mrr_at_3=fmean(s[2] for s in scores),
    )


def duplicate_probes(vectors):
    # Controlled context variations exercise policy, not independent incident labels.
    when = datetime(2026, 1, 1, tzinfo=UTC)

    def case(area, day):
        return SimpleNamespace(
            category_id="C003", created_at=when + timedelta(days=day), locality=area, taluka=area
        )

    policy = RankingPolicy()
    results = []
    for a, b in combinations(sorted(vectors), 2):
        va, vb = vectors[a], vectors[b]
        same = compare(case("A", 0), case("A", 1), va, vb, policy)
        different = compare(case("A", 0), case("B", 1), va, vb, policy)
        late = compare(case("A", 0), case("A", policy.window_days + 1), va, vb, policy)
        if different is not None or late is not None:
            raise ValueError("Incident context gate failed")
        results.append(
            dict(
                languages=[a, b],
                cosine=math.fsum(x * y for x, y in zip(va, vb, strict=True)),
                same_context_score=same.score if same else None,
                different_locality_candidate=False,
                outside_window_candidate=False,
            )
        )
    return results


def encode_roster(roster, *args):
    from native_pilot_sandbox import ROOT, run
    from stage_native_model_pilot import verify_resources

    verify_resources()
    root = ROOT / "e5-python"
    safe_path(root / "model")
    for artifact in (root / "model").iterdir():
        safe_path(artifact, regular_file=True)
    raw, measurement = run(
        root / "python.exe", ["-I", "-B", str(root / "code/e5_pilot_worker.py"), *args], timeout=160
    )
    data = json.loads(raw)
    vec = data["vectors"]
    for group, items in roster.items():
        if vec[group].keys() != items.keys():
            raise ValueError("Incomplete E5 projection set")
        for key, value in vec[group].items():
            v = validate_vector(value, 384)
            norm = math.hypot(*v)
            if abs(norm - 1) > 1e-5:
                raise ValueError("Unexpected embedding normalization")
            vec[group][key] = tuple(x / norm for x in v)
    return vec, measurement, data


def catalog_evidence(language, catalog):
    roster = dict(passages={k: v[0] for k, v in catalog.items()}, queries=STATEMENTS)
    vec, measurement, _ = encode_roster(roster, "--catalog")
    query = vec["queries"][language]
    ranks = sorted(
        (
            (math.fsum(a * b for a, b in zip(query, v, strict=True)), k)
            for k, v in vec["passages"].items()
        ),
        reverse=True,
    )
    (score, key), (second, _) = ranks[:2]
    return dict(
        category=key if score >= 0.85 and score - second >= 0.02 else None,
        nearest=key,
        cosine=score,
        margin=score - second,
        measurement=measurement,
    )


def execute():
    docs, queries, roster = approved_corpus(Path("D:/Samadhan-RAG-Lab/offline-input/labels.json"))
    vec, measurement, data = encode_roster(roster)
    return dict(
        task="semantic",
        model=MODEL.model_revision,
        measurement=measurement,
        load_ms=data["load_ms"],
        encode_ms=data["batch_ms"],
        retrieval=retrieval(docs, queries, vec),
        lexical_baseline=lexical_baseline(docs, queries),
        duplicates=duplicate_probes(vec["incidents"]),
        passage_stress=[
            {"pair": [a, b], "interpretation": meaning, "context": result}
            for a, b, meaning in (
                ("W1", "W2", "similar service interruption across languages"),
                ("W1", "W3", "same service, different fault"),
            )
            for result in duplicate_probes({k: vec["passages"][k] for k in (a, b)})
        ],
        independent_labels=0,
    )


if __name__ == "__main__":
    print(json.dumps(execute(), allow_nan=False))
