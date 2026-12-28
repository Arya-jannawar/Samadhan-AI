"""Validated provisional local extraction contract."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: Literal["local_deterministic"] = "local_deterministic"
    summary: None = None
    problem_description: str = Field(min_length=1, max_length=10000)
    problem_provenance: Literal["citizen_verbatim"] = "citizen_verbatim"
    reported_locality: str | None
    reported_taluka: str | None
    incident_date: date | None = None
    duration: None = None
    urgency: None = None
    missing_information: list[Literal["locality", "taluka", "incident_date"]]
    uncertain: Literal[True] = True
    location_provenance: Literal["citizen_provided"] = "citizen_provided"
