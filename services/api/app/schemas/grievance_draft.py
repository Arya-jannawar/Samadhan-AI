"""Strict citizen-facing schemas; all complaint content is confidential."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.classification import ClassificationResult
from app.schemas.extraction import ExtractionResult

Language = Literal["en", "hi", "mr"]


class DraftCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    complaint_text: str = Field(min_length=1, max_length=10000)
    language: Language
    locality: str | None = Field(default=None, max_length=255)
    taluka: str | None = Field(default=None, max_length=255)

    @field_validator("complaint_text")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Complaint is required")
        return value


class DraftEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_version: int = Field(ge=1)
    complaint_text: str | None = Field(default=None, min_length=1, max_length=10000)
    language: Language | None = None
    locality: str | None = Field(default=None, max_length=255)
    taluka: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_changes(self):
        fields = self.model_fields_set - {"expected_version"}
        if (
            not fields
            or (
                "complaint_text" in fields
                and (self.complaint_text is None or not self.complaint_text.strip())
            )
            or ("language" in fields and self.language is None)
        ):
            raise ValueError("Invalid draft update")
        return self


class ExpectedVersion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_version: int = Field(ge=1)


class DraftView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    complaint_text: str
    language: Language
    locality: str | None
    taluka: str | None
    summary: str | None
    classification_state: str
    human_review_required: bool
    state: str
    version: int
    created_at: datetime
    updated_at: datetime


class AnalysisView(BaseModel):
    draft: DraftView
    extraction: ExtractionResult
    classification: ClassificationResult


FieldCode = Literal["locality", "taluka", "incident_date"]


class IntakeAdvisoryView(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: Literal["groq_advisory"] = "groq_advisory"
    provider: Literal["fictional_transport", "groq_intake", "openai_intake"]
    summary: str = Field(min_length=1, max_length=400)
    clarification_field: FieldCode | None
    clarification: str | None = Field(default=None, max_length=240)
    missing_information: list[FieldCode] = Field(max_length=3)


class StructuredIntakeEligibility(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    fixture_only: Literal[True] = True
    provider_available: bool
    eligible: bool


class StructuredIntakeView(BaseModel):
    draft: DraftView
    extraction: ExtractionResult
    classification: ClassificationResult
    advisory: IntakeAdvisoryView
