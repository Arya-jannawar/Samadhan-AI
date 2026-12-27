"""Fictional evaluation arithmetic, report reproducibility and roster integrity."""

import json

import pytest
from services.api.benchmarks.phase11 import INVENTORY, Observation, report, score


def test_fictional_report_reproduces_across_runs():
    saved = json.loads(INVENTORY.with_name("evaluation.json").read_text(encoding="utf8"))
    assert report() == saved
    assert saved["review"] == "pending_independent_adjudication"
    for run in saved["runs"].values():
        assert run["all"]["speech_wer"] is None
        assert sum(run[lang]["n"] for lang in ("en", "hi", "mr")) == run["all"]["n"]


def test_known_transcript_error_and_missing_observations():
    case = dict(
        id="1",
        reference="a b",
        category="water",
        duplicate=True,
        deadline_state="on_track",
        evidence=["road"],
    )
    observation = Observation(
        id="1",
        transcript="a c",
        category="review",
        duplicate=False,
        deadline_state="breached",
        ranked=["water", "road"],
    )
    metrics = score([case], [observation])
    assert metrics["speech_wer"] == 0.5 and metrics["speech_cer"] == pytest.approx(1 / 3)
    assert metrics["rag_mrr"] == 0.5 and metrics["rag_recall_at_2"] == 1
    assert metrics["duplicate_fn"] == 1 and metrics["duplicate_precision"] is None
    assert metrics["classification_accuracy"] == metrics["sla_state_accuracy"] == 0
    for rows in ([], [observation, observation]):
        with pytest.raises(ValueError):
            score([case], rows)
    with pytest.raises(ValueError):
        score([case], [observation.model_copy(update={"ranked": ["road", "road"]})])
