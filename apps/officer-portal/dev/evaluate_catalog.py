"""Read-only aggregate evaluation on the locally imported, synthetic organizer batch."""

import json
from collections import Counter
from pathlib import Path
from time import perf_counter

from evaluate_history import aggregate, retrospective_risk
from officer_lab import lab_path
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Category, HistoricalGrievance, ImportRun
from app.services.catalog_advisory import suggest
from app.services.classification import classify_local
from app.services.review_source import APPROVED_HASHES

# Authored challenge inputs. These exercise branches; they are not an independent holdout.
PROBES = (
    ("en", "A pothole is blocking the lane.", "C001"),
    ("hi", "हमारी सड़क पर गड्ढा है।", "C001"),
    ("mr", "घरासमोर खड्डा पडला आहे.", "C001"),
    ("mixed", "यह streetlight बंद है", "C009"),
    ("en", "Urgent: an exposed wire near the gate.", "C010"),
    ("hi", "यहाँ उत्पीड़न की शिकायत है।", "C017"),
    ("mr", "येथे छळ होत आहे.", "C017"),
    ("mixed", "streetlight और खुला तार", None),
    ("en", "Please help.", None),
)


def assess():
    lab_path()
    with SessionLocal() as db:
        if (
            dict(db.execute(select(ImportRun.dataset_name, ImportRun.checksum)).all())
            != APPROVED_HASHES
        ):
            raise ValueError("Expected pinned organizer batch")
        cats = {c.id: c for c in db.scalars(select(Category))}
        rows = db.scalars(select(HistoricalGrievance)).all()
        if len(rows) != 800:
            raise ValueError("Expected only the 800 imported synthetic records")
        runs = {}
        for mode in ("accepted_exact_name", "catalog", "directory_tfidf"):
            matrix = Counter()
            routed = withheld = review_escapes = restricted = 0
            restricted_abstentions = restricted_misrouted = 0
            durations = []
            for row in rows:
                before = perf_counter()
                if mode == "directory_tfidf":
                    advisory = suggest(db, row.source_payload["complaint_text"])
                    predicted = cats.get(advisory.get("category_id"))
                    department = advisory.get("department_id")
                    review = True
                else:
                    result = classify_local(
                        db, row.source_payload["complaint_text"], catalog=mode == "catalog"
                    )
                    predicted = cats.get(result.candidate_category_id)
                    department = result.recommended_department_id
                    review = result.human_review_required
                durations.append(1000 * (perf_counter() - before))
                target = cats[row.category_id]
                matrix[target.external_id, predicted.external_id if predicted else "ABSTAIN"] += 1
                routed += int(department == row.department_id)
                withheld += int(not predicted)
                if target.is_sensitive or target.is_identity_hiding:
                    restricted += 1
                    review_escapes += int(not review)
                    restricted_abstentions += int(predicted is None)
                    restricted_misrouted += int(
                        predicted is not None
                        and not (predicted.is_sensitive or predicted.is_identity_hiding)
                    )
            labels = sorted({a for a, b in matrix})
            per_class = {}
            precision, recall = {}, {}
            for label in labels:
                tp = matrix[label, label]
                actual = sum(n for (a, b), n in matrix.items() if a == label)
                proposed = sum(n for (a, b), n in matrix.items() if b == label)
                precision[label] = tp / proposed if proposed else None
                recall[label] = tp / actual if actual else None
                per_class[label] = 2 * tp / (actual + proposed) if actual + proposed else None
            durations.sort()
            runs[mode] = {
                "cases": len(rows),
                "correct": sum(matrix[c, c] for c in labels),
                "accuracy": sum(matrix[c, c] for c in labels) / len(rows),
                "macro_f1": sum(per_class.values()) / len(labels),
                "per_category_precision":precision, "per_category_recall":recall,
                "per_category_f1": per_class,
                "department_accuracy": routed / len(rows),
                "abstentions": withheld,
                "restricted_cases": restricted,
                "restricted_abstentions": restricted_abstentions,
                "restricted_suggested_ordinary": restricted_misrouted,
                "restricted_escaped_mandatory_review": review_escapes,
                "p50_ms": durations[399],
                "p95_ms": durations[759],
                "confusion": {
                    a: {b: n for (label, b), n in matrix.items() if label == a} for a in labels
                },
            }
        probes = []
        for language, text, expected in PROBES:
            result = classify_local(db, text, catalog=True)
            c = cats.get(result.candidate_category_id)
            probes.append(
                dict(
                    language=language,
                    expected=expected,
                    proposed=c.external_id if c else None,
                    retained_for_review=result.human_review_required,
                )
            )
        return {
            "dataset": "organizer synthetic; category and department columns used as supplied labels",
            "classification": runs,
            **aggregate(rows, cats),
            "out_of_time_sla":retrospective_risk(rows, cats),
            "concept_retrieval_proxy":aggregate(rows, cats, concept_space=True)["historical_search_proxy"],
            "authored_probes": probes,
            "independently_reviewed_cases": 0,
            "semantic_rag_recall": None,
            "real_audio_wer": None,
        }


if __name__ == "__main__":
    import sys

    Path(sys.argv[1]).write_text(json.dumps(assess(), indent=2) + "\n", "utf8")
