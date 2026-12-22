"""Explicit preview, confirmation and safe citizen tracking schemas."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.classification import ClassificationResult
from app.schemas.grievance_draft import DraftView


class AnswerView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    question_type: Literal["locality", "taluka", "onset"]
    answer: str | None
    is_unknown: bool


class PreviewView(BaseModel):
    draft: DraftView
    classification: ClassificationResult
    missing_information: list[str]
    clarification_answers: list[AnswerView]
    preview_token: str


class ConfirmationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_version: int = Field(ge=1)
    confirmed: Literal[True]
    preview_token: str = Field(min_length=1, max_length=2048)

    @field_validator("confirmed", mode="before")
    @classmethod
    def require_explicit_true(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation is required")
        return value


class GrievanceView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    reference: str
    status: str
    complaint_text: str | None
    language: str | None
    locality: str | None
    taluka: str | None
    human_review_required: bool
    version: int
    created_at: datetime | None

    @field_validator("created_at")
    @classmethod
    def normalize_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class StatusView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    previous_status: str | None
    new_status: str
    reason_code: str
    created_at: datetime
