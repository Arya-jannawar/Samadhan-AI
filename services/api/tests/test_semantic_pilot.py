"""Engineering checks for metadata gates and source receipts, using explicit test vectors."""

from pathlib import Path

import pytest


def test_scoped_sources_and_incident_gates(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "tools"))
    from semantic_pilot import duplicate_probes, retrieval

    vec = (1.0,) + (0.0,) * 383
    docs = {
        "A": ("A", "water", "supply", "Ordinary test projection."),
        "B": ("B", "works", "lighting", "Other department."),
    }
    queries = {"q1": ("q1", "water", "supply", "test", ["A"])}
    result = retrieval(docs, queries, {"passages": {"A": vec, "B": vec}, "queries": {"q1": vec}})
    assert [h["source"] for h in result["queries"][0]["hits"]] == ["A"]
    assert result["recall_at_3"] == 1 and result["precision_at_3"] == pytest.approx(1 / 3)
    (pair,) = duplicate_probes({"en": vec, "mr": vec})
    assert pair["same_context_score"] > 0
    assert not pair["different_locality_candidate"] and not pair["outside_window_candidate"]


def test_question_uses_validated_fields_and_language(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "tools"))
    from pilot_languages import QUESTIONS, next_question

    fields = dict(description="reported", location=None, onset=None, clarify=None)
    for language, prompts in QUESTIONS.items():
        assert next_question(language, fields) == prompts["location"]
        assert next_question(language, fields | {"location": "confirmed"}) == prompts["onset"]
        assert (
            next_question(language, fields | {"location": "confirmed", "onset": "confirmed"})
            is None
        )


def test_supervisor_cannot_skip_a_staging_subdirectory(tmp_path):
    from app.rag.storage_paths import safe_path

    child = tmp_path / "ordinary.txt"
    child.write_text("fictional")
    with pytest.raises(ValueError, match="Unexpected supervisor volume"):
        safe_path(child, supervisor_checked_volume=tmp_path)
    assert safe_path(child, regular_file=True) == child


def test_scoped_but_irrelevant_query_abstains(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "tools"))
    from semantic_pilot import retrieval

    docs = {"A": ("A", "water", "supply", "ordinary fixture")}
    queries = {"q": ("q", "water", "supply", "query", ["A"])}
    result = retrieval(
        docs,
        queries,
        {
            "passages": {"A": (1.0,) + (0.0,) * 383},
            "queries": {"q": (0.0, 1.0) + (0.0,) * 382},
        },
    )
    assert result["queries"][0]["hits"] == []
    assert result["recall_at_3"] == 0


def test_grammar_blocks_unsupported_place_and_date(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "tools"))
    from run_native_pilot import grounded_schema

    from benchmarks.local_model_pilot import Proposal

    props = grounded_schema(Proposal, "Street lamps remain dark.", {"C009": "lighting"})[
        "properties"
    ]
    assert props["location"]["enum"] == props["onset"]["enum"] == [None]
    assert props["category"]["enum"] == [None, "C009"]
    assert "Street lamps" in props["description"]["enum"]


def test_repetition_check_preserves_short_repetitions(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "tools"))
    from run_native_pilot import repeated_clause

    assert repeated_clause("a b c d a b c d")
    assert not repeated_clause("very very slow")
    assert not repeated_clause("a b c then a b c")
