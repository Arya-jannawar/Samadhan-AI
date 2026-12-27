"""Offline restart rehearsal for the proposed saver. Never constructs application tools."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langsmith import tracing_context

from app.workflow.graph import build


class ReviewOnly:
    provider = None

    def facts(self, _state):
        return {"resource_version": 1, "approved_policy": False, "gate": "classification_review"}


def rehearsal(open_saver):
    run = str(uuid4())
    cfg = {"configurable": {"thread_id": run}, "recursion_limit": 20, "callbacks": []}
    state = dict(
        schema_version=1,
        run=run,
        actor=str(uuid4()),
        resource=str(uuid4()),
        kind="draft",
        correlation=str(uuid4()),
        node="privacy",
        outcome="running",
        decisions=0,
        retry=0,
    )
    with tracing_context(enabled=False):
        with open_saver() as first:
            graph, _ = build(ReviewOnly(), lambda _: None, saver=first)
            graph.invoke(state, cfg)
            before = graph.get_state(cfg)
            assert before.interrupts and before.values["gate"] == "classification_review"
        with open_saver() as second:
            rebuilt, _ = build(ReviewOnly(), lambda _: None, saver=second)
            after = rebuilt.get_state(cfg)
            assert after.values == before.values and after.interrupts == before.interrupts
            assert set(after.values) <= set(state) | {"gate", "resource_version", "approved_policy"}
            # A restored graph does not establish authority to resume a business operation.
            second.delete_thread(run)
            assert not rebuilt.get_state(cfg).values


def main():
    from contextlib import contextmanager, nullcontext

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=["memory", "sqlite"])
    args = parser.parse_args()
    serde = JsonPlusSerializer(
        pickle_fallback=False, allowed_json_modules=[], allowed_msgpack_modules=[]
    )
    if args.backend == "memory":
        saver = InMemorySaver(serde=serde)
        rehearsal(lambda: nullcontext(saver))
        print("PASS graph reconstruction with the same in-memory saver")
    else:
        # Optional candidate dependency. No installation or download at runtime.
        from langgraph.checkpoint.sqlite import SqliteSaver

        with TemporaryDirectory() as directory:

            @contextmanager
            def open_saver():
                with closing(
                    sqlite3.connect(Path(directory) / "fictional.sqlite", check_same_thread=False)
                ) as connection:
                    yield SqliteSaver(connection, serde=serde)

            rehearsal(open_saver)
        print("PASS SQLite checkpoint close/reopen, inspection and deletion")


if __name__ == "__main__":
    main()
