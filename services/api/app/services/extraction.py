"""Local extraction performs no network, translation or semantic inference."""

import re
from datetime import date

from app.models import GrievanceDraft
from app.schemas.extraction import ExtractionResult


def reported_start(text):
    """Accept one explicitly labeled ISO onset. Other dates require clarification."""
    matches = re.findall(
        r"(?:\b(?:started on|started|since|onset)|तारीख|दिनांक)\s*:?\s*([0-9]{4}-[0-9]{2}-[0-9]{2})(?![0-9])",
        text,
        re.I,
    )
    if len(set(matches)) != 1:
        return None
    try:
        return date.fromisoformat(matches[0])
    except ValueError:
        return None


def extract_local(draft: GrievanceDraft) -> ExtractionResult:
    missing = []
    if not draft.locality:
        missing.append("locality")
    if not draft.taluka:
        missing.append("taluka")
    onset = reported_start(draft.complaint_text)
    if onset is None:
        missing.append("incident_date")
    return ExtractionResult(
        incident_date=onset,
        problem_description=draft.complaint_text,
        reported_locality=draft.locality,
        reported_taluka=draft.taluka,
        missing_information=missing,
    )
