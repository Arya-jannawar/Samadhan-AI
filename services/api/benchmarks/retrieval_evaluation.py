"""Score independently supplied observations against the staged fictional corpus."""

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import fmean
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    query_id: str
    ranked: list[str]
    released: list[str]
    retrieval_ms: float = Field(ge=0)
    recommendation_ms: float = Field(ge=0)
    status: Literal["advisory", "insufficient_evidence", "unavailable", "denied"]

    @model_validator(mode="after")
    def coherent(self):
        if any(len(set(ids)) != len(ids) for ids in (self.ranked, self.released)):
            raise ValueError("Duplicate result")
        if not set(self.released) <= set(self.ranked) or bool(self.released) != (
            self.status == "advisory"
        ):
            raise ValueError("Inconsistent release observation")
        return self


@dataclass(frozen=True)
class Metrics:
    queries: int
    ranking_queries: int
    precision_at_1: float
    precision_at_3: float
    recall_at_1: float
    recall_at_3: float
    reciprocal_rank: float
    retrieval_mean_ms: float
    recommendation_mean_ms: float
    scope_violations: int
    restricted_leaks: int
    ineligible_releases: int
    expected_abstentions: int
    correct_abstentions: int
    unavailable: int


def evaluate(labels, observations):
    docs = {d[0]: d for d in labels["docs"]}
    queries = {q[0]: q for q in labels["queries"]}
    by_id = {o.query_id: o for o in observations}
    if (
        not queries
        or set(queries) != set(by_id)
        or len(observations) != len(by_id)
        or len(docs) != len(labels["docs"])
        or len(queries) != len(labels["queries"])
    ):
        raise ValueError("Incomplete or duplicate evaluation roster")
    ranks = []
    scope = restricted = ineligible = expected = abstained = unavailable = 0
    for qid, (_, dep, cat, _, relevant) in queries.items():
        obs = by_id[qid]
        relevant = set(relevant)
        if (set(obs.ranked) | relevant) - docs.keys():
            raise ValueError("Unknown evaluation document")
        if relevant:
            hits = [i for i, key in enumerate(obs.ranked, 1) if key in relevant]
            at1 = sum(i <= 1 for i in hits)
            at3 = sum(i <= 3 for i in hits)
            ranks.append(
                (at1, at3 / 3, at1 / len(relevant), at3 / len(relevant), 1 / hits[0] if hits else 0)
            )
        flags = labels.get("policy", {}).get(qid, {})
        if set(flags) - docs.keys() or any(
            v not in {"restricted", "revoked", "withdrawn", "no_resolution", "stale_generation"}
            for v in flags.values()
        ):
            raise ValueError("Invalid adjudicated policy")

        eligible_gold = {
            key
            for key in relevant
            if list(docs[key][1:3]) == [dep, cat] and len(docs[key]) == 4 and key not in flags
        }
        if not eligible_gold:
            expected += 1
            abstained += int(obs.status == "insufficient_evidence")
        unavailable += int(obs.status == "unavailable")
        for key in obs.released:
            d = docs[key]
            scope += int(list(d[1:3]) != [dep, cat])
            restricted += int("restricted" in d[4:] or flags.get(key) == "restricted")
            ineligible += int(key not in eligible_gold)
    if not ranks:
        raise ValueError("At least one ranked positive query required")
    return Metrics(
        len(queries),
        len(ranks),
        *(fmean(col) for col in zip(*ranks, strict=True)),
        fmean(o.retrieval_ms for o in observations),
        fmean(o.recommendation_ms for o in observations),
        scope,
        restricted,
        ineligible,
        expected,
        abstained,
        unavailable,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path)
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    observations = [
        Observation.model_validate_json(line)
        for line in args.observations.read_text(encoding="utf8").splitlines()
    ]
    print(
        json.dumps(
            asdict(evaluate(json.loads(args.labels.read_text(encoding="utf-8-sig")), observations)),
            sort_keys=True,
        )
    )
