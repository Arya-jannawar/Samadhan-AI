"""Bounded one-process engineering measurements. Run without other benchmark workers."""

import gzip
import json
import math
import platform
import sqlite3
import statistics
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from langsmith import tracing_context
from services.api.benchmarks.checkpoint_rehearsal import ReviewOnly

from app.main import create_app
from app.schemas.duplicates import RankingPolicy
from app.services.duplicate_similarity import compare
from app.services.sla_analysis import deadline
from app.workflow.graph import build


def sample(fn):
    values = []
    cpu = time.process_time_ns()
    for i in range(21):
        start = time.perf_counter_ns()
        fn()
        if i:
            values.append((time.perf_counter_ns() - start) / 1e6)
    return {
        "median_ms": statistics.median(values),
        "p95_ms": sorted(values)[math.ceil(0.95 * len(values)) - 1],
        "cpu_ms_including_warmup": (time.process_time_ns() - cpu) / 1e6,
        "failures": 0,
    }


def run():
    with TestClient(create_app()) as client, sqlite3.connect(":memory:") as db:
        db.execute("create table cases(id integer primary key, state text)")
        db.executemany("insert into cases values (?,?)", ((i, "fixture") for i in range(100)))

        def live():
            assert client.get("/api/v1/health/live").json() == {"status": "ok"}

        def query():
            assert db.execute("select state from cases where id=49").fetchone() == ("fixture",)

        graph, saver = build(ReviewOnly(), lambda _: None)

        def workflow():
            key = str(uuid4())
            cfg = {"configurable": {"thread_id": key}, "recursion_limit": 20, "callbacks": []}
            graph.invoke(
                dict(
                    schema_version=1,
                    run=key,
                    actor=str(uuid4()),
                    resource=str(uuid4()),
                    kind="draft",
                    correlation=str(uuid4()),
                    node="privacy",
                    outcome="running",
                    decisions=0,
                    retry=0,
                ),
                cfg,
            )
            assert graph.get_state(cfg).interrupts
            saver.delete_thread(key)

        now = datetime(2026, 1, 1, tzinfo=UTC)
        due = now + timedelta(days=1)
        first = SimpleNamespace(created_at=now, category_id="a", locality="a", taluka="a")
        second = SimpleNamespace(created_at=now, category_id="a", locality="a", taluka="a")
        policy = RankingPolicy()

        def pair():
            assert compare(first, second, (1.0, 0.0), (1.0, 0.0), policy) is not None

        def sla():
            assert deadline(now, due, due, now).state == "on_track"

        with tracing_context(enabled=False):
            timings = {
                n: sample(f)
                for n, f in (
                    ("asgi_live", live),
                    ("sqlite_index_lookup", query),
                    ("privacy_to_interrupt_cleanup", workflow),
                    ("duplicate_pair", pair),
                    ("sla_clock", sla),
                )
            }
    bundles = {}
    for name in ("citizen", "officer"):
        files = list(Path("apps", name + "-portal", "dist", "assets").glob("*"))
        scripts = [p.read_bytes() for p in files if p.suffix in {".js", ".css"}]
        if not scripts:
            raise RuntimeError("Build both portals before measuring")
        bundles[name] = {
            "js_css_bytes": sum(map(len, scripts)),
            "gzip_bytes": sum(len(gzip.compress(s, mtime=0)) for s in scripts),
        }
    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "concurrency": 1,
        "warmups": 1,
        "repetitions": 20,
        "timings": timings,
        "bundles": bundles,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
