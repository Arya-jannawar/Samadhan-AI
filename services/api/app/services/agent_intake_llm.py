"""Multilingual conversational intake projection for approved fictional fixtures."""

import json
import os
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.workflow.contracts import Language

AGENT_SYSTEM = (
    "You are Samadhan, a grievance intake officer for a district portal in India. "
    "Speak in the requested language (English, Hindi, or Marathi). "
    "Use only the coded issue. Ask one short question if location is missing. "
    "When location_supplied or reply_supplied is true, offer a preview for citizen review. "
    "Leave locality, taluka and urgency null. Never infer missing details."
)


class AgentProjection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, str_strip_whitespace=True)

    assistant_message: str = Field(min_length=1, max_length=600)
    locality: str | None = Field(default=None, max_length=255)
    taluka: str | None = Field(default=None, max_length=255)
    urgency: Literal["low", "medium", "high", "critical"] | None = None
    ready_for_analysis: bool
    model_confidence: float = Field(ge=0, le=1)


def agent_intake_approved() -> bool:
    return os.environ.get("SAMADHAN_AGENT_INTAKE") == "approved"


def agent_request_body(
    *,
    model: str,
    language: Language,
    issue: Literal["water_service"],
    location_supplied: bool,
    reply_supplied: bool,
    completion_limit_key: Literal["max_tokens", "max_completion_tokens"],
) -> dict:
    payload = {
        "language": language,
        "issue": issue,
        "location_supplied": location_supplied,
        "reply_supplied": reply_supplied,
    }
    schema = AgentProjection.model_json_schema()
    # Groq structured outputs require every property key in required (nullable via anyOf).
    schema["required"] = list(schema["properties"])
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": AGENT_SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "agent_intake",
                "strict": True,
                "schema": schema,
            },
        },
    }
    body[completion_limit_key] = 1200
    return body


def parse_agent_completion(result: dict) -> AgentProjection:
    try:
        (choice,) = result["choices"]
        if choice["finish_reason"] != "stop":
            raise ValueError("incomplete")
        return AgentProjection.model_validate_json(choice["message"]["content"])
    except (KeyError, IndexError, ValidationError, ValueError) as exc:
        raise ValueError("invalid_agent_response") from exc