"""Groq REST transport for explicitly injected fictional test transports only."""

import io
import json
import struct
from typing import Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from app.core.logging import request_correlation_id
from app.workflow.contracts import ExtractionOutput, Language, ProjectionWithheld, ProposalOutput

TEXT_MODEL = "openai/gpt-oss-20b"
AUDIO_MODEL = "whisper-large-v3-turbo"
LanguageCode = Literal["en", "hi", "mr"]


class ProviderUnavailable(Exception):
    """Messages are allowlisted diagnostic codes."""


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    summary: str = Field(max_length=400)
    missing: list[Literal["locality", "taluka", "incident_date"]] = Field(max_length=3)
    category: UUID | None
    department: UUID | None
    clarification: str | None = Field(max_length=240)
    reason: Literal["matched", "ambiguous", "insufficient_information"]


def pcm_wav(data: bytes):
    """Accept only canonical mono 16-bit PCM, bounded before parsing."""
    if not 46 <= len(data) <= 44 + 48000 * 2 * 30:
        raise ProviderUnavailable("audio_size")
    header = struct.unpack("<4sI4s4sIHHIIHH4sI", data[:44])
    riff, length, wave, fmt, block, codec, channels, rate, speed, align, bits, tag, size = header
    if (
        (riff, wave, fmt, block, codec, channels, align, bits, tag)
        != (b"RIFF", b"WAVE", b"fmt ", 16, 1, 1, 2, 16, b"data")
        or length != len(data) - 8
        or size != len(data) - 44
        or size % 2
        or rate not in (16000, 24000, 44100, 48000)
        or speed != rate * 2
        or size > speed * 30
    ):
        raise ProviderUnavailable("unsupported_audio")


class GroqLabProvider:
    """No default network path. The owner approved local adapter validation only."""

    def __init__(self, *, credential: SecretStr | None = None, transport=None):
        self._credential = credential
        self._transport = transport

    @property
    def available(self):
        return bool(
            self._credential
            and self._credential.get_secret_value().strip()
            and isinstance(self._transport, httpx.MockTransport)
        )

    def _request(self, path, **kwargs):
        if not self.available:
            raise ProviderUnavailable("provider_disabled")
        headers = {
            "Authorization": "Bearer " + self._credential.get_secret_value(),
            "Accept-Encoding": "identity",
        }
        correlation = request_correlation_id.get()
        if correlation:
            try:
                headers["X-Request-ID"] = str(UUID(correlation))
            except ValueError:
                raise ProviderUnavailable("invalid_context") from None
        try:
            with httpx.Client(
                base_url="https://api.groq.com/openai/v1/",
                transport=self._transport,
                headers=headers,
                timeout=8,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                with client.stream("POST", path, **kwargs) as response:
                    if response.status_code == 429:
                        raise ProviderUnavailable("rate_limited")
                    if response.status_code != 200:
                        raise ProviderUnavailable("provider_unavailable")
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ProviderUnavailable("invalid_response")
                    body = bytearray()
                    for chunk in response.iter_raw():
                        if len(body) + len(chunk) > 32768:
                            raise ProviderUnavailable("invalid_response")
                        body.extend(chunk)
            return json.loads(body)
        except (httpx.HTTPError, UnicodeError, ValueError):
            pass
        raise ProviderUnavailable("provider_unavailable")

    def extract_draft(self, language, missing, statement):
        # Only these existing fictional intake fixtures have an approved text projection.
        # Exact matching prevents an added name, address, or instruction reaching the model.
        fixture = {
            "en": "Fictional water issue",
            "hi": "काल्पनिक पानी की समस्या",
            "mr": "काल्पनिक पाण्याची समस्या English",
        }.get(language)
        if not fixture or statement != fixture:
            raise ProjectionWithheld()
        result = self.structured(language, missing, approved_issue="water_service")
        return ExtractionOutput(missing=tuple(result.missing))

    def structured(
        self,
        language: Language,
        missing: ExtractionOutput,
        category: UUID | None = None,
        department: UUID | None = None,
        *,
        approved_issue: Literal["water_service"] | None = None,
    ):
        # All outbound inputs are bounded codes. Never accept arbitrary citizen text here.
        if language not in ("en", "mr", "hi"):
            raise ProviderUnavailable("unsupported_language")
        if approved_issue not in (None, "water_service"):
            raise ProviderUnavailable("projection_withheld")
        data = dict(
            issue=approved_issue,
            language=language,
            missing=missing.missing,
            category=str(category) if category else None,
            department=str(department) if department else None,
        )
        result = self._request(
            "chat/completions",
            json={
                "model": TEXT_MODEL,
                "max_completion_tokens": 1000,
                "messages": [
                    {
                        "role": "system",
                        "content": "Return an advisory. Use only supplied identifiers. Abstain when uncertain.",
                    },
                    {"role": "user", "content": json.dumps(data)},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "grievance",
                        "strict": True,
                        "schema": Extraction.model_json_schema(),
                    },
                },
            },
        )
        try:
            (choice,) = result["choices"]
            if choice["finish_reason"] != "stop":
                raise ValueError
            parsed = Extraction.model_validate_json(choice["message"]["content"])
            if (
                parsed.category not in (category, None)
                or parsed.department not in (department, None)
                or (parsed.category is None) != (parsed.department is None)
                or tuple(parsed.missing) != missing.missing
            ):
                raise ValueError
            return parsed
        except (ValueError, TypeError, KeyError, ValidationError):
            pass
        raise ProviderUnavailable("invalid_response")

    def extract(self, language, missing):
        result = self.structured(language, missing)
        return ExtractionOutput(missing=tuple(result.missing))

    def classify(self, language, category, department):
        result = self.structured(language, ExtractionOutput(missing=()), category, department)
        # No calibrated confidence exists. Current graph routes this response to human review.
        return ProposalOutput(
            category=result.category if result.reason == "matched" else None,
            department=result.department if result.reason == "matched" else None,
            confidence=None,
        )

    def transcribe_fixture(
        self, data: bytes, language: LanguageCode, *, consent: bool, eligible_audio: bytes | None
    ):
        # The approved fixture bytes come from the lab caller, never from a browser assertion.
        if consent is not True or eligible_audio is None or data != eligible_audio:
            raise ProviderUnavailable("audio_withheld")
        if language not in ("en", "hi", "mr"):
            raise ProviderUnavailable("unsupported_language")
        pcm_wav(data)
        result = self._request(
            "audio/transcriptions",
            files={"file": ("fixture.wav", io.BytesIO(data), "audio/wav")},
            data={"model": AUDIO_MODEL, "language": language},
        )
        if not isinstance(result, dict) or not isinstance(result.get("text"), str):
            raise ProviderUnavailable("invalid_response")
        transcript = result["text"].strip()
        if not 1 <= len(transcript) <= 2000:
            raise ProviderUnavailable("invalid_response")
        return transcript
