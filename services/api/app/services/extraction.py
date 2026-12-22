"""Local extraction performs no network, translation or semantic inference."""

from app.models import GrievanceDraft
from app.schemas.extraction import ExtractionResult


def extract_local(draft: GrievanceDraft) -> ExtractionResult:
    missing = []
    if not draft.locality:
        missing.append("locality")
    if not draft.taluka:
        missing.append("taluka")
    missing.append("incident_date")
    return ExtractionResult(
        problem_description=draft.complaint_text,
        reported_locality=draft.locality,
        reported_taluka=draft.taluka,
        missing_information=missing,
    )
