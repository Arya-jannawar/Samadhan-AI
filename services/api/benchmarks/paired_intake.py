"""Compare frozen independent labels with two prediction arms. No inference or file export."""

from collections import Counter
from math import ceil
from statistics import fmean
from typing import Literal

from pydantic import Field, model_validator
from services.api.benchmarks.local_model_pilot import FieldName, Language, Strict


class Item(Strict):
    case_id: str = Field(min_length=1, max_length=60)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class Label(Item):
    language: Language
    category: str | None
    department: str | None
    clarify: FieldName | None
    reviewers: list[str] = Field(min_length=2, max_length=2)
    adjudicator: str | None
    disputed: bool
    permission: Literal["local_model_scoring"]

    @model_validator(mode="after")
    def independent(self):
        ids = [*self.reviewers, *([self.adjudicator] if self.adjudicator is not None else [])]
        normalized = [v.strip().casefold() for v in ids]
        if (
            not all(normalized)
            or len(set(normalized)) != len(ids)
            or (self.disputed and not self.adjudicator)
        ):
            raise ValueError("Independent review required")
        return self


class Prediction(Item):
    status: Literal["ok", "failed"]
    category: str | None
    department: str | None
    clarify: FieldName | None
    elapsed_ms: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def coherent(self):
        if self.status == "failed" and any((self.category, self.department, self.clarify)):
            raise ValueError("Failed observation has outputs")
        return self


def keyed(records):
    mapping = {r.case_id: r for r in records}
    if len(mapping) != len(records):
        raise ValueError("Duplicate case ID")
    return mapping


def summarize(pairs, directory):
    total = len(pairs)
    matrix = Counter()
    covered = correct = dept_correct = clarify_correct = abstained = invalid = failures = 0
    correct_covered = 0
    latencies = []
    for label, prediction in pairs:
        latencies.append(prediction.elapsed_ms)
        ok = prediction.status == "ok"
        actual, predicted = label.category, prediction.category
        valid = predicted in directory if predicted is not None else prediction.department is None
        if predicted in directory:
            valid = prediction.department == directory[predicted]
        failures += not ok
        invalid += ok and not valid
        decision = ok and valid and predicted is not None
        covered += decision
        abstained += ok and valid and predicted is None
        correct += ok and valid and predicted == actual
        correct_covered += decision and predicted == actual
        dept_correct += ok and valid and prediction.department == label.department
        clarify_correct += ok and valid and prediction.clarify == label.clarify
        outcome = "FAILED" if not ok else "INVALID" if not valid else predicted or "ABSTAIN"
        matrix[actual or "ABSTAIN", outcome] += 1

    per_category = {}
    for code in sorted(directory):
        tp = matrix[code, code]
        actual_n = sum(n for (a, _), n in matrix.items() if a == code)
        proposed_n = sum(n for (_, b), n in matrix.items() if b == code)
        per_category[code] = dict(
            support=actual_n,
            precision=tp / proposed_n if proposed_n else None,
            recall=tp / actual_n if actual_n else None,
            f1=2 * tp / (actual_n + proposed_n) if actual_n + proposed_n else None,
        )
    represented = [m["f1"] for m in per_category.values() if m["support"]]
    latencies.sort()
    return dict(
        n=total,
        correct=correct,
        accuracy=correct / total if total else None,
        covered=covered,
        coverage=covered / total if total else None,
        abstentions=abstained,
        covered_accuracy=correct_covered / covered if covered else None,
        failures=failures,
        invalid=invalid,
        department_correct=dept_correct,
        clarification_correct=clarify_correct,
        categories=per_category,
        macro_f1=fmean(represented) if represented else None,
        confusion=[dict(expected=a, observed=b, count=n) for (a, b), n in sorted(matrix.items())],
        p50_ms=latencies[ceil(total * 0.5) - 1] if total else None,
        p95_ms=latencies[ceil(total * 0.95) - 1] if total else None,
    )


def compare(labels, baseline, candidate, directory):
    """Coordinator verifies permissions, authority and protected label-file hash before calling."""
    truth = keyed(labels)
    if not truth or not directory:
        raise ValueError("Reviewed labels and frozen directory required")
    for label in labels:
        if label.category is None and label.department is None:
            continue
        if label.category not in directory or directory[label.category] != label.department:
            raise ValueError("Label outside the frozen directory")
    report = {}
    for name, observations in (("baseline", baseline), ("candidate", candidate)):
        arm = keyed(observations)
        if arm.keys() != truth.keys() or any(arm[k].digest != v.digest for k, v in truth.items()):
            raise ValueError("Incomplete or mismatched paired observations")
        pairs = [(v, arm[k]) for k, v in truth.items()]
        report[name] = {
            lang: summarize([p for p in pairs if lang == "all" or p[0].language == lang], directory)
            for lang in ("all", "en", "hi", "mr", "mixed")
        }
    return report


def main():
    """Score a pre-frozen packet locally. Output contains aggregates only."""
    import argparse
    import hashlib
    import hmac
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("labels", "directory", "baseline", "candidate"):
        parser.add_argument("--" + key, type=Path, required=True)
        parser.add_argument("--" + key + "-sha256", required=True)
    args = parser.parse_args()

    def read(key):
        path = getattr(args, key)
        with path.open("rb") as stream:
            raw = stream.read(1_000_001)
        if len(raw) > 1_000_000 or not hmac.compare_digest(
            hashlib.sha256(raw).hexdigest(), getattr(args, key + "_sha256")
        ):
            raise ValueError("Input differs from frozen packet")
        return json.loads(raw)

    try:
        directory = read("directory")
        if (
            not isinstance(directory, dict)
            or not directory
            or any(
                not isinstance(code, str) or not isinstance(dept, str)
                for code, dept in directory.items()
            )
        ):
            raise ValueError("Invalid directory")
        labels = [Label.model_validate(v) for v in read("labels")]
        arms = [
            [Prediction.model_validate(v) for v in read(key)] for key in ("baseline", "candidate")
        ]
        result = compare(labels, *arms, directory)
    except (OSError, ValueError, TypeError, KeyError):
        parser.exit(2, "Frozen evaluation packet is invalid or incomplete.\n")
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
