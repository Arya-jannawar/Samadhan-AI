"""Exact category-name matching is advisory, not semantic classification."""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.policy import evaluate_privacy_policy
from app.models import Category, Department
from app.schemas.classification import ClassificationResult
from app.services.privacy import load_category_policy


def classify_local(session: Session, complaint: str) -> ClassificationResult:
    categories = list(session.scalars(select(Category).order_by(Category.id).limit(501)))
    unknown = evaluate_privacy_policy(is_sensitive=None, is_identity_hiding=None)
    if len(categories) > 500:
        return ClassificationResult(
            state="unclassified", reason="directory_unavailable", privacy_reason=unknown.reason
        )
    matches = [
        item
        for item in categories
        if item.name.strip()
        and re.search(
            r"(?<!\w)" + re.escape(item.name.strip()) + r"(?!\w)", complaint, re.IGNORECASE
        )
    ]
    if len(matches) != 1:
        return ClassificationResult(
            state="unclassified",
            reason="ambiguous" if matches else "no_match",
            privacy_reason=unknown.reason,
        )
    candidate = matches[0]
    privacy, department_id = load_category_policy(session, candidate.id)
    department = session.get(Department, department_id) if department_id else None
    if department is None:
        return ClassificationResult(
            state="unclassified", reason="directory_unavailable", privacy_reason=unknown.reason
        )
    return ClassificationResult(
        state="proposed",
        candidate_category_id=candidate.id,
        recommended_department_id=department.id,
        reason="candidate",
        privacy_reason=privacy.reason,
    )
