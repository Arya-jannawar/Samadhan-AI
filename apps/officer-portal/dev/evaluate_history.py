"""Local aggregate evaluation only. Never releases text, neighbors or source IDs."""

from collections import Counter
from datetime import UTC, date, datetime, timedelta
from math import hypot
from statistics import mean

from app.services.catalog_advisory import concept_scores, features
from app.services.classification import ALIASES
from app.services.sla_analysis import deadline


def aggregate(rows, categories, *, concept_space=False):
    directory = tuple(
        sorted(
            (
                c.external_id,
                " ".join(
                    (
                        c.name,
                        c.source_payload.get("subcategory", ""),
                        *ALIASES.get(c.external_id, ()),
                    )
                ),
            )
            for c in categories.values()
            if c.source_payload.get("category_id") == c.external_id
        )
    )
    history = []
    outcomes = Counter()
    matched = 0
    for record in rows:
        item = record.source_payload
        start = date.fromisoformat(item["submission_date"])
        end = date.fromisoformat(item["resolution_date"]) if item["resolution_date"] else None
        if end is None:
            outcomes["no_resolution_date"] += 1
        else:
            at = datetime.combine(start, datetime.min.time(), UTC)
            closed = datetime.combine(end, datetime.min.time(), UTC)
            due = at + timedelta(days=int(item["sla_days"]))
            actual = deadline(at, due, due, closed, closed).state
            expected = (
                "resolved_after_sla"
                if (end - start).days > int(item["sla_days"])
                else "resolved_within_sla"
            )
            outcomes[actual] += 1
            matched += int(actual == expected)
        cat = categories[record.category_id]
        if (
            cat.is_sensitive is not False
            or cat.is_identity_hiding is not False
            or any(item[k] != "False" for k in ("sensitive", "identity_hiding"))
        ):
            continue
        vector = (
            {key: score for score, key in concept_scores(directory, item["complaint_text"])}
            if concept_space
            else features(item["complaint_text"])
        )
        norm = hypot(*vector.values())
        if norm:
            history.append((record.external_id, start, end, record.category_id, vector, norm))
    precision, recall, rank = [], [], []
    for uid, submitted, _, category, query, norm in history:
        # Only strictly earlier completed cases. The category is withheld from the ranking.
        scores = []
        relevant = 0
        for key, _, completed, target, vec, length in history:
            if uid == key or completed is None or completed >= submitted:
                continue
            score = sum(value * vec.get(term, 0) for term, value in query.items()) / (norm * length)
            scores.append((score, key, target == category))
            relevant += int(target == category)
        if relevant and len(scores) >= 3:
            top = sorted(scores, key=lambda x: (-x[0], x[1]))[:3]
            hits = [i for i, (_, _, positive) in enumerate(top, 1) if positive]
            precision.append(len(hits) / 3)
            recall.append(len(hits) / relevant)
            rank.append(1 / hits[0] if hits else 0)
    return {
        "sla": {
            "reference": "elapsed calendar days, date-only resolution and source SLA",
            "arithmetic_matches": matched,
            "outcomes": dict(outcomes),
        },
        "historical_search_proxy": {
            "algorithm": "explicit catalog-concept cosine"
            if concept_space
            else "exact cosine word/character features on local synthetic text",
            "relevance_proxy": "same supplied category, no independent relevance judgments",
            "queries_with_prior_relevant_and_three_candidates": len(rank),
            "precision_at_3": mean(precision) if rank else None,
            "recall_at_3": mean(recall) if rank else None,
            "mrr_at_3": mean(rank) if rank else None,
        },
    }


def retrospective_risk(rows, categories):
    """Expanding historical baseline on the latest fifth of ordinary submission dates."""
    dated = []
    for record in rows:
        item = record.source_payload
        category = categories[record.category_id]
        if (
            category.is_sensitive is not False
            or category.is_identity_hiding is not False
            or any(item[key] != "False" for key in ("sensitive", "identity_hiding"))
        ):
            continue
        start = date.fromisoformat(item["submission_date"])
        end = date.fromisoformat(item["resolution_date"]) if item["resolution_date"] else None
        if end is None or end >= start:
            dated.append((start, end, record.category_id, int(item["sla_days"])))
    dates = sorted({r[0] for r in dated})
    if len(dates) < 5:
        return {"eligible": False}
    boundary = dates[len(dates) * 4 // 5]
    squared = {"department_category_history": [], "global_history": []}
    censored = unsupported = breaches = 0
    for start, end, category, days in dated:
        if start < boundary:
            continue
        if end is None:
            censored += 1
            continue
        previous = [
            (key, (closed - opened).days > span)
            for opened, closed, key, span in dated
            if closed is not None and closed < start
        ]
        group = [breached for key, breached in previous if key == category]
        if not group:
            unsupported += 1
            continue
        truth = (end - start).days > days
        breaches += int(truth)
        for label, samples in (
            ("department_category_history", group),
            ("global_history", [v for _, v in previous]),
        ):
            estimate = (1 + sum(samples)) / (2 + len(samples))
            squared[label].append((estimate - int(truth)) ** 2)
    return {
        "cutoff": boundary.isoformat(),
        "scored": len(squared["global_history"]),
        "censored_excluded": censored,
        "no_prior_category": unsupported,
        "observed_breaches": breaches,
        "brier_score": {k: mean(v) if v else None for k, v in squared.items()},
        "scope": "retrospective synthetic completed cases; no operational calibration",
    }
