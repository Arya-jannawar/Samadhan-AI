"""Qualify a frozen local review inventory before scoring new fictional holdouts."""

import hashlib
import json
import unicodedata
from pathlib import Path

from services.api.benchmarks.phase11 import INVENTORY


def fingerprint(text):
    normalized = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    return hashlib.sha256(normalized.encode()).hexdigest()


def reviewed_inventory(path: Path, approved_sha256: str, excluded_texts):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != approved_sha256:
        raise ValueError("Approval digest mismatch")
    data = json.loads(raw.decode("utf-8-sig"))
    if data.get("domain") != "reviewed_fictional_holdout" or not data.get("version"):
        raise ValueError("Unknown inventory domain or version")
    known = json.loads(INVENTORY.read_text(encoding="utf-8-sig"))
    seen = {fingerprint(c["text"]) for c in known["cases"]} | {
        fingerprint(t) for t in excluded_texts
    }
    ids = {c["id"] for c in known["cases"]}
    languages = set()
    for case in data["cases"]:
        digest = fingerprint(case["text"])
        reviewers = case.get("reviewers", [])
        if (
            not case["text"].strip()
            or digest in seen
            or not case["id"]
            or case["id"] in ids
            or len(reviewers) != 2
            or any(not isinstance(x, str) or not x.strip() for x in reviewers)
            or len(set(reviewers)) != 2
            or case.get("privacy_approved") is not True
            or case.get("adjudicated") is not True
            or not case.get("origin")
            or case["language"] not in {"en", "hi", "mr"}
        ):
            raise ValueError("Ineligible or duplicate review item")
        seen.add(digest)
        ids.add(case["id"])
        languages.add(case["language"])
    if languages != {"en", "hi", "mr"}:
        raise ValueError("Incomplete language roster")
    return data
