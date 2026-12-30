"""Citizen agent intake turn contracts."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.grievance_draft import AnalysisView, DraftView
from app.schemas.grievance_registration import PreviewView


class AgentHistoryTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    role: Literal["assistant", "citizen"]
    content: str = Field(min_length=1, max_length=2000)


class AgentTurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    expected_version: int = Field(ge=1)
    citizen_message: str | None = Field(default=None, max_length=2000)
    history: list[AgentHistoryTurn] = Field(default_factory=list, max_length=24)


class AgentTurnResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft: DraftView
    assistant_message: str
    status: Literal["questioning", "ready_for_preview", "unavailable"]
    provider: Literal["openai_intake", "groq_intake"] | None = None
    analysis: AnalysisView | None = None
    preview: PreviewView | None = None


class AgentEligibility(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_available: bool
    eligible: bool