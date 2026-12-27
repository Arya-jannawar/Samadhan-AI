"""Offline migration, evaluation and target controls. No PostgreSQL or ML connection."""

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from services.api.benchmarks.postgres_lab import target
from services.api.benchmarks.retrieval_evaluation import Observation, evaluate
from sqlalchemy import create_engine, inspect, text


def test_metric_denominators_and_policy_leakage():
    labels = {
        "docs": [
            ["a", "A", "c", "fictional"],
            ["b", "B", "c", "fictional", "restricted"],
            ["c", "A", "c", "fictional"],
            ["d", "A", "c", "fictional"],
        ],
        "queries": [
            ["q", "A", "c", "fictional", ["a", "c"]],
            ["other", "A", "c", "fictional", ["d"]],
        ],
        "policy": {"other": {"d": "withdrawn"}},
    }
    rows = [
        Observation(
            query_id="q",
            ranked=["b", "c", "a"],
            released=["b", "a"],
            status="advisory",
            retrieval_ms=1,
            recommendation_ms=4,
        ),
        Observation(
            query_id="other",
            ranked=["d"],
            released=[],
            status="insufficient_evidence",
            retrieval_ms=3,
            recommendation_ms=6,
        ),
    ]
    m = evaluate(labels, rows)
    assert (
        m.precision_at_1,
        m.recall_at_1,
        m.precision_at_3,
        m.recall_at_3,
        m.reciprocal_rank,
    ) == (0.5, 0.5, 0.5, 1, 0.75)
    assert (
        m.scope_violations,
        m.restricted_leaks,
        m.expected_abstentions,
        m.correct_abstentions,
    ) == (1, 1, 1, 1)
    assert (m.retrieval_mean_ms, m.recommendation_mean_ms) == (2, 5)
    with pytest.raises(ValueError):
        evaluate(labels, rows[:1])
    with pytest.raises(ValueError):
        Observation.model_validate(rows[0].model_dump() | {"released": ["unknown"]})


def test_lab_refuses_other_root(tmp_path):
    with pytest.raises(ValueError):
        target(tmp_path, str(uuid4()))


def test_review_migration_and_offline_postgres(tmp_path):
    repo = Path(__file__).resolve().parents[3]
    url = "sqlite:///" + (tmp_path / "migration.sqlite").as_posix()

    def migrate(*args, db=url, success=True):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "alembic", *args],
            cwd=repo,
            env=os.environ | {"SAMADHAN_DATABASE_URL": db},
            capture_output=True,
            text=True,
            errors="replace",
        )
        assert (result.returncode == 0) == success, result.stderr
        return result.stdout

    migrate("upgrade", "e91a62f347bc")
    migrate("upgrade", "head")
    migrate("check")
    migrate("downgrade", "e91a62f347bc")
    migrate("upgrade", "head")
    migrate("check")
    ddl = migrate(
        "upgrade",
        "e91a62f347bc:0d74c4a21f88",
        "--sql",
        db="postgresql://offline.invalid/render_only",
    )
    assert "BEFORE UPDATE OR DELETE OR TRUNCATE" in ddl and "rag_review_decisions" in ddl
    engine = create_engine(url)
    with engine.begin() as db:
        assert len(inspect(db).get_foreign_keys("rag_review_decisions")) == 7
        assert db.scalar(text("SELECT count(*) FROM rag_review_decisions")) == 0
    engine.dispose()
