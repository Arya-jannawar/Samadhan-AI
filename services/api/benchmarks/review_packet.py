"""Export only the input side of the staged fictional inventory for independent review."""

import argparse
import json

from services.api.benchmarks.phase11 import INVENTORY


def packet():
    data = json.loads(INVENTORY.read_text(encoding="utf-8-sig"))
    return {
        "schema": 1,
        "purpose": "fictional reviewer worksheet",
        "reviewer_code": None,
        "category_choices": ["water", "road", "review"],
        "evidence_documents": data["directory"],
        "evidence_order": ["water", "road"],
        "deadline_hours": 24,
        "items": [
            {
                "id": c["id"],
                "language": c["language"],
                "fictional_statement": c["text"],
                "fixture_pair_same_place": c["same_place"],
                "fixture_vectors": "parallel" if c["semantic_overlap"] else "orthogonal",
                "elapsed_hours": c["elapsed_hours"],
                "category_label": None,
                "relevant_document_ids": None,
                "pair_label": None,
                "deadline_state": None,
                "language_comments": None,
                "audio_status": "no_approved_clip",
                "verbatim_transcript": None,
            }
            for c in data["cases"]
        ],
    }


if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(packet(), ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
