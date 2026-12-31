"""Exact category-name matching is advisory, not semantic classification."""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.policy import evaluate_privacy_policy
from app.models import Category, Department
from app.schemas.classification import ClassificationResult
from app.services.privacy import load_category_policy
from app.services.whatsapp_nlu import analyze_message

# Exact alternative names for a subset of organizer subcategories. These are
# authored search terms, never trusted labels or permission to act.
ALIASES = {
    "C001": ("pothole", "potholes", "गड्ढा", "खड्डा"),
    "C003": ("pipeline leakage", "pipe leak", "leaking pipe", "broken water pipe", "burst pipe", "पाइप फट गया", "पाईप फुटला", "पाणी गळत", "pipe गळती", "पाइप रिसाव", "पाईप गळती"),
    "C004": (
        "no water",
        "water outage",
        "low water pressure",
        "water supply has stopped",
        "water supply stopped",
        "water stopped",
        "पानी नहीं आ रहा",
        "पाणी येत नाही",
        "पाणीपुरवठा बंद",
        "pani nahi aa raha",
        "paani nahi aa raha",
        "no tap water",
    ),
    "C005": ("dirty water", "गंदा पानी", "गढूळ पाणी", "दूषित पाणी", "ganda pani", "muddy water", "contaminated water"),
    "C006": ("missed waste collection", "कचरा नहीं उठाया", "कचरा उचलला नाही"),
    "C008": ("blocked drain", "clogged drain", "नाली जाम", "गटार तुंबले"),
    "C009": ("streetlight", "street light", "स्ट्रीट लाइट", "पथदिवा", "सड़क की बत्ती", "रस्त्याचा दिवा"),
    "C010": ("exposed wire", "खुला तार", "उघडी तार"),
    "C017": ("harassment", "उत्पीड़न", "छळ"),
    "C028": ("wrong department", "गलत विभाग", "चुकीचा विभाग"),
}


def classify_local(session: Session, complaint: str, *, catalog=False) -> ClassificationResult:
    categories = list(session.scalars(select(Category).order_by(Category.id).limit(501)))
    unknown = evaluate_privacy_policy(is_sensitive=None, is_identity_hiding=None)
    if len(categories) > 500:
        return ClassificationResult(
            state="unclassified", reason="directory_unavailable", privacy_reason=unknown.reason
        )
    text = (complaint or "").strip()
    if len(text) < 5 or not re.search(r"[A-Za-z\u0900-\u097F]{2,}", text):
        return ClassificationResult(
            state="unclassified", reason="no_match", privacy_reason=unknown.reason
        )
    nlu = analyze_message(text)
    if nlu.intent in ("greeting", "general_info", "unrelated", "spam_malicious"):
        return ClassificationResult(
            state="unclassified", reason="no_match", privacy_reason=unknown.reason
        )
    matches = []
    specific = []
    def mentioned(name):
        return bool(name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", complaint, re.IGNORECASE))

    for item in categories:
        if mentioned(item.name.strip()):
            matches.append(item)
        if catalog and item.source_payload.get("category_id") == item.external_id:
            terms = (item.source_payload.get("subcategory", ""), *ALIASES.get(item.external_id, ()))
            if any(mentioned(term) for term in terms):
                specific.append(item)
    if specific:
        families = {item.name.casefold() for item in specific}
        matches = specific + [item for item in matches if item.name.casefold() not in families]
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
