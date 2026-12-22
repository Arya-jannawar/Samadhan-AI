"""Bounded clarification responses, with explicit unknown values."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class QuestionView(BaseModel):
    id: str
    question_type: Literal["locality", "taluka", "onset"]
    question: str
    required: Literal[False] = False


class ClarificationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_version: int = Field(ge=1)
    unknown: bool
    answer: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def valid_answer(self):
        if (self.unknown and self.answer is not None) or (
            not self.unknown and (self.answer is None or not self.answer.strip())
        ):
            raise ValueError("Provide an answer or mark it unknown")
        return self
