"""Strict source binding for reviewable batches; contains only approved file fingerprints."""

import hashlib
import json

from sqlalchemy import select

from app.models import ImportRun
from app.models.review import review_sources

APPROVED_HASHES = {
    "department_directory": "b4d2be047f36ad622db6fdedd98284b4c3b20996321df671a4a9e21b162938b1",
    "grievance_category_master": "ac74d7cf079cba9f1d4d668151be216285b42eac82a6e021c1fd0c6404e74c94",
    "mock_grievance_history": "75c0dc27811ea86db86975f81e061a1940b7dbb8a1eeadf1c02e0b1754d3418e",
}


def payload_digest(row):
    return hashlib.sha256(
        json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def validate_domain_bytes(dataset, sources):
    hashes = {n: hashlib.sha256(raw).hexdigest() for n, raw in sources.items()}
    if dataset == "official_historical" and hashes == APPROVED_HASHES:
        return
    if dataset == "fictional_fixture" and not set(hashes.values()).intersection(
        APPROVED_HASHES.values()
    ):
        return
    raise ValueError("Source inventory incompatible with review domain")


def source_checksum(db, history, dataset):
    row = (
        db.execute(
            select(review_sources, ImportRun.checksum, ImportRun.dataset_name, ImportRun.status)
            .join(ImportRun, ImportRun.id == review_sources.c.import_id)
            .where(review_sources.c.historical_id == history.id)
        )
        .mappings()
        .one_or_none()
    )
    if history.source_payload.get("grievance_id") != history.external_id:
        raise ValueError("Historical identifier differs from source")
    if not row or (
        row.dataset,
        row.department_id,
        row.category_id,
        row.payload_digest,
        row.dataset_name,
        row.status,
    ) != (
        dataset,
        history.department_id,
        history.category_id,
        payload_digest(history.source_payload),
        "mock_grievance_history",
        "completed",
    ):
        raise ValueError("Verified review source unavailable")
    if (
        dataset == "official_historical"
        and row.checksum != APPROVED_HASHES["mock_grievance_history"]
    ):
        raise ValueError("Unverified official source")
    return row.checksum
