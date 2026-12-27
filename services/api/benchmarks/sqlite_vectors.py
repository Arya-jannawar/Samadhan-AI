"""Run from the repository root with python -m services.api.benchmarks.sqlite_vectors."""

import argparse
import json
import math
import random
import statistics
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import perf_counter
from uuid import UUID

from app.rag.contracts import (
    ApprovedMetadata,
    IndexSpec,
    MetadataFilter,
    SourceProvenance,
    VectorQuery,
)
from app.rag.embeddings import MODEL
from app.rag.preprocessing import content_digest
from app.rag.sqlite_storage import FLOATS, SQLiteGenerationStorage
from app.rag.vector_store import LocalVectorStore, VectorRow


def run(root, count, scorer):
    try:
        import psutil
    except ImportError:
        psutil = None

    rng = random.Random(421)
    spec = IndexSpec(
        index_version="bench",
        model=MODEL,
        dataset="fictional_fixture",
        dataset_version="bench",
        policy_version="bench",
    )
    meta = ApprovedMetadata(department_id=UUID(int=1), category_id=UUID(int=2))
    provenance = SourceProvenance(
        dataset=spec.dataset,
        dataset_version="bench",
        policy_version="bench",
        document_revision=UUID(int=3),
    )
    rows = tuple(
        VectorRow(
            historical_id=UUID(int=i + 1),
            metadata=meta,
            provenance=provenance,
            sanitized_digest=content_digest("fictional"),
            embedding=tuple(rng.uniform(-1, 1) for _ in range(384)),
        )
        for i in range(count)
    )
    store = LocalVectorStore(root, SQLiteGenerationStorage(scorer))
    query = VectorQuery(
        embedding=(1.0,) + (0.0,) * 383,
        top_k=50,
        filters=MetadataFilter(department_id=meta.department_id, category_id=meta.category_id),
    )

    def reference(row):
        length = math.hypot(*row.embedding)
        packed = FLOATS.unpack(FLOATS.pack(*(x / length for x in row.embedding)))
        return (-packed[0] / math.hypot(*packed), row.historical_id)

    expected = [r.historical_id for r in sorted(rows, key=reference)[:50]]
    t = perf_counter()
    first = store.publish(spec, rows, previous=None, revalidate=lambda: None)
    build = perf_counter() - t

    def size():
        return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())

    first_size = size()
    latency = {}
    for k in (1, 5, 50):
        q = query.model_copy(update={"top_k": k})
        samples = []
        for i in range(11):
            t = perf_counter()
            hits = store.search_published(spec, q).hits
            elapsed = (perf_counter() - t) * 1000
            assert [h.historical_id for h in hits] == expected[:k]
            if i:
                samples.append(elapsed)
        latency[k] = [
            round(statistics.median(samples), 2),
            round(sorted(samples)[math.ceil(0.95 * len(samples)) - 1], 2),
        ]
    staged, release = Event(), Event()

    def barrier():
        staged.set()
        if not release.wait(60):
            raise TimeoutError("benchmark reader timeout")

    with ThreadPoolExecutor(max_workers=3) as pool:
        t = perf_counter()
        replacement = pool.submit(
            store.publish, spec, rows[count // 10 :], previous=first, revalidate=barrier
        )
        if not staged.wait(120):
            release.set()
            replacement.result()
            raise TimeoutError("benchmark writer timeout")
        try:
            start = perf_counter()
            readers = [pool.submit(store.search_published, spec, query) for _ in range(2)]
            for reader in readers:
                result = reader.result()
                assert (
                    result.generation == first
                    and [h.historical_id for h in result.hits] == expected
                )
            concurrent = perf_counter() - start
        finally:
            release.set()
        second = replacement.result()
        replace = perf_counter() - t
    assert store.search_published(spec, query).generation == second
    mem = psutil.Process().memory_info() if psutil is not None else None
    return dict(
        rows=count,
        scorer=scorer,
        build_s=round(build, 3),
        replace_including_reader_barrier_s=round(replace, 3),
        concurrent_two_reads_s=round(concurrent, 3),
        latency_ms_median_p95=latency,
        first_bytes=first_size,
        retained_bytes=size(),
        peak_working_set_bytes=getattr(mem, "peak_wset", None),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--rows", type=int, choices=(800, 5000, 10000), default=800)
    parser.add_argument("--scorer", choices=("stdlib", "numpy"), required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.root) as work:
        print(json.dumps(run(Path(work), args.rows, args.scorer)))
