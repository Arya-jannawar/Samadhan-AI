"""Measure the in-process authorized case event selection, excluding HTTP and SQL."""

import json
from datetime import UTC, datetime, timedelta
from math import ceil
from statistics import median
from time import perf_counter_ns
from uuid import UUID

from app.workflow.contracts import Event
from app.workflow.runtime import Entry, WorkflowRuntime


def run():
    runtime = WorkflowRuntime(None, clock=lambda: 0)
    dep, resource, correlation = (UUID(int=i) for i in (1, 2, 3))
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(128):
        run_id = UUID(int=i + 10)
        same = i % 4 == 0
        target = resource if same else UUID(int=i + 1000)
        runtime.entries[run_id] = Entry(
            {"kind": "grievance", "resource": str(target)}, 900, source_department=str(dep)
        )
        for j in range(32):
            stamp = start + timedelta(milliseconds=i * 32 + j)
            runtime._event(
                Event(
                    run=run_id,
                    correlation=correlation if i % 8 == 0 else run_id,
                    started=stamp,
                    finished=stamp,
                    node="privacy",
                    tool="current_scope",
                    outcome="running",
                    retry=0,
                    handoff="rag",
                )
            )
    timings = {}
    for name, selector in (("case", None), ("correlation", correlation), ("no_match", UUID(int=4))):
        samples = []
        for i in range(101):
            before = perf_counter_ns()
            events = runtime.case_events(resource, dep, selector)
            elapsed = (perf_counter_ns() - before) / 1e6
            assert len(events) == (0 if name == "no_match" else 100)
            assert all(a.started <= b.started for a, b in zip(events, events[1:], strict=False))
            assert selector is None or all(e.correlation == selector for e in events)
            if i:
                samples.append(elapsed)
        timings[name] = {
            "median_ms": median(samples),
            "p95_ms": sorted(samples)[ceil(0.95 * len(samples)) - 1],
        }
    return {"runs": 128, "events_per_run": 32, "samples_per_selector": 100, "timings": timings}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
