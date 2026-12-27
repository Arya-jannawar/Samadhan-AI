"""Offline scoring on a fixed fictional roster. No provider or file discovery."""

import argparse
import hashlib
import json
import unicodedata
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Category, Department
from app.schemas.duplicates import RankingPolicy
from app.services.classification import classify_local
from app.services.duplicate_similarity import compare
from app.services.sla_analysis import deadline

ROOT = Path(__file__).resolve().parents[3]
INVENTORY = ROOT / "docs/phase11/fictional-inventory.json"
Label = Literal["water", "road", "review"]


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    category: Label
    transcript: str | None = Field(max_length=500)
    ranked: list[Literal["water", "road"]] = Field(max_length=2)
    duplicate: bool
    deadline_state: Literal["on_track", "approaching_deadline", "breached"]


def distance(reference, prediction):
    previous = list(range(len(prediction) + 1))
    for i, left in enumerate(reference, 1):
        current = [i]
        for j, right in enumerate(prediction, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (left != right)))
        previous = current
    return previous[-1]


def score(cases, observations):
    by_id = {row.id: row for row in observations}
    if (
        not cases
        or len(by_id) != len(observations)
        or len(cases) != len(by_id)
        or ({c["id"] for c in cases} != by_id.keys())
    ):
        raise ValueError("Missing, duplicate or unexpected observation")
    confusion = Counter()
    binary = Counter()
    rank_sum = recall = relevant = abstentions = sla = 0
    word_errors = char_errors = words = chars = spoken = 0
    for c in cases:
        o = by_id[c["id"]]
        if len(o.ranked) != len(set(o.ranked)):
            raise ValueError("Duplicate rank")
        confusion[c["category"], o.category] += 1
        binary[c["duplicate"], o.duplicate] += 1
        sla += o.deadline_state == c["deadline_state"]
        gold = set(c["evidence"])
        if gold:
            relevant += 1
            recall += len(gold.intersection(o.ranked)) / len(gold)
            rank_sum += next((1 / i for i, d in enumerate(o.ranked, 1) if d in gold), 0)
        elif not o.ranked:
            abstentions += 1
        if o.transcript is not None:
            ref, hyp = [
                unicodedata.normalize("NFC", t).casefold().strip()
                for t in (c["reference"], o.transcript)
            ]
            if not ref:
                raise ValueError("Empty reference")
            spoken += 1
            words += len(ref.split())
            chars += len(ref)
            word_errors += distance(ref.split(), hyp.split())
            char_errors += distance(ref, hyp)
    n = len(cases)
    tp, fp, fn = binary[True, True], binary[False, True], binary[True, False]

    def ratio(a, b):
        return a / b if b else None

    predicted_review = sum(v for (_, b), v in confusion.items() if b == "review")
    correct_covered = sum(v for (a, b), v in confusion.items() if a == b and b != "review")
    labels = sorted({c["category"] for c in cases} | {o.category for o in observations})
    per_category = {}
    f1 = []
    for label in labels:
        actual = sum(v for (a, _), v in confusion.items() if a == label)
        predicted = sum(v for (_, b), v in confusion.items() if b == label)
        hits = confusion[label, label]
        label_f1 = 2 * hits / (actual + predicted)
        if actual:
            f1.append(label_f1)
        per_category[label] = dict(
            support=actual,
            predicted=predicted,
            precision=ratio(hits, predicted),
            recall=ratio(hits, actual),
            f1=label_f1,
        )

    return dict(
        n=n,
        classification_accuracy=sum(v for (a, b), v in confusion.items() if a == b) / n,
        classification_macro_f1_present=sum(f1) / len(f1),
        per_category=per_category,
        confusion_actual_by_predicted={a: {b: confusion[a, b] for b in labels} for a in labels},
        abstention_rate=predicted_review / n,
        coverage=(n - predicted_review) / n,
        covered_accuracy=ratio(correct_covered, n - predicted_review),
        sensitive_failure_rate=None,
        invalid_provider_proposal_rate=None,
        duplicate_false_positive_rate=ratio(fp, fp + binary[False, False]),
        duplicate_false_negative_rate=ratio(fn, fn + tp),
        candidate_review_fraction=(tp + fp) / n,
        breach_true_positive=sum(
            c["deadline_state"] == "breached" and by_id[c["id"]].deadline_state == "breached"
            for c in cases
        ),
        breach_false_negative=sum(
            c["deadline_state"] == "breached" and by_id[c["id"]].deadline_state != "breached"
            for c in cases
        ),
        breach_false_positive=sum(
            c["deadline_state"] != "breached" and by_id[c["id"]].deadline_state == "breached"
            for c in cases
        ),
        speech_observations=spoken,
        speech_reference_words=words,
        speech_wer=ratio(word_errors, words),
        speech_cer=ratio(char_errors, chars),
        duplicate_tp=tp,
        duplicate_fp=fp,
        duplicate_fn=fn,
        duplicate_tn=binary[False, False],
        duplicate_precision=ratio(tp, tp + fp),
        duplicate_recall=ratio(tp, tp + fn),
        duplicate_f1=ratio(2 * tp, 2 * tp + fp + fn),
        rag_mrr=ratio(rank_sum, relevant),
        rag_recall_at_2=ratio(recall, relevant),
        rag_positive_queries=relevant,
        rag_correct_abstentions=abstentions,
        rag_expected_abstentions=n - relevant,
        sla_state_accuracy=sla / n,
    )


def local_observations(data):
    engine = create_engine("sqlite://")
    Department.__table__.create(engine)
    Category.__table__.create(engine)
    start = datetime(2026, 1, 1, tzinfo=UTC)
    due = start + timedelta(days=1)
    output = []
    with Session(engine) as db:
        department = Department(id=str(UUID(int=1)), external_id="demo", name="Fictional")
        db.add(department)
        names = {}
        for lang, terms in data["directory"].items():
            for code, name in zip(("water", "road"), terms, strict=True):
                key = str(UUID(int=2 + len(names)))
                names[key] = code
                db.add(
                    Category(
                        id=key,
                        external_id=f"{lang}-{code}",
                        name=name,
                        responsible_department_id=department.id,
                        is_sensitive=False,
                        is_identity_hiding=False,
                    )
                )
        db.flush()
        for c in data["cases"]:
            category = classify_local(db, c["text"])
            # Tiny lexical retriever over two fictional documents per language.
            ranked = [
                code
                for code, term in zip(
                    ("water", "road"), data["directory"][c["language"]], strict=True
                )
                if term.casefold() in c["text"].casefold().split()
            ]
            first = SimpleNamespace(
                created_at=start, category_id="fixture", locality="A", taluka="A"
            )
            other = "A" if c["same_place"] else "B"
            second = SimpleNamespace(
                created_at=start, category_id="fixture", locality=other, taluka=other
            )
            vector = (1.0, 0.0) if c["semantic_overlap"] else (0.0, 1.0)
            pair = compare(first, second, (1.0, 0.0), vector, RankingPolicy())
            output.append(
                Observation(
                    id=c["id"],
                    category=names.get(category.candidate_category_id, "review"),
                    ranked=ranked,
                    duplicate=pair is not None,
                    transcript=None,
                    deadline_state=deadline(
                        start, due, due, start + timedelta(hours=c["elapsed_hours"])
                    ).state,
                )
            )
    engine.dispose()
    return output


def report(observations_file=None, *, reviewed=None):
    raw = INVENTORY.read_bytes()
    data = reviewed if reviewed is not None else json.loads(raw.decode("utf-8-sig"))
    cases = data["cases"]
    local = local_observations(data)
    constant = [
        Observation(
            id=c["id"],
            category="review",
            transcript=None,
            ranked=[],
            duplicate=False,
            deadline_state="on_track",
        )
        for c in cases
    ]
    runs = {"fixed_abstain_on_track": constant, "local_sql_lexical_fixture_vectors_clock": local}
    if observations_file:
        runs["supplied_observations"] = [
            Observation.model_validate(r)
            for r in json.loads(observations_file.read_text(encoding="utf-8-sig"))
        ]
    scores = {}
    for name, rows in runs.items():
        scores[name] = {"all": score(cases, rows)}
        for lang in ("en", "hi", "mr"):
            subset = [c for c in cases if c["language"] == lang]
            ids = {c["id"] for c in subset}
            scores[name][lang] = score(subset, [o for o in rows if o.id in ids])
    return {
        "schema": 1,
        "scope": "reviewed_fictional_holdout"
        if reviewed is not None
        else "fictional_engineering_only",
        "review": data["review"],
        "inventory_sha256": hashlib.sha256(
            json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "runs": scores,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observations", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reviewed-inventory", type=Path)
    parser.add_argument("--approved-sha256")
    parser.add_argument(
        "--development-texts",
        type=Path,
        help="Frozen JSON array of additional excluded development statements",
    )
    args = parser.parse_args()
    reviewed = None
    if any((args.reviewed_inventory, args.approved_sha256, args.development_texts)):
        from services.api.benchmarks.reviewed_inventory import reviewed_inventory

        if not all((args.reviewed_inventory, args.approved_sha256, args.development_texts)):
            parser.error("Supply the complete approved holdout and exclusion inventory")
        reviewed = reviewed_inventory(
            args.reviewed_inventory,
            args.approved_sha256,
            json.loads(args.development_texts.read_text(encoding="utf-8-sig")),
        )
    result = json.dumps(
        report(args.observations, reviewed=reviewed), sort_keys=True, indent=2, allow_nan=False
    )
    if args.output:
        args.output.write_text(result + "\n", encoding="utf8")
    else:
        print(result)
