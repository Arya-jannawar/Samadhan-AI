"""Advisory category matches are not authoritative classification."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class ClassificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    state: Literal["unclassified", "proposed"]
    candidate_category_id: str | None = None
    recommended_department_id: str | None = None
    source: Literal["local_exact_name"] = "local_exact_name"
    reason: Literal["no_match", "ambiguous", "candidate", "directory_unavailable"]
    human_review_required: Literal[True] = True
    privacy_reason: str
