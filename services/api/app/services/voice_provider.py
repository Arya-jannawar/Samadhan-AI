"""Groq REST adapters. Only the fictional adapter is accepted by the web lab."""

import io
import json
import os
import struct
from contextvars import ContextVar
from typing import Literal, Protocol
from uuid import UUID

import httpx
from pydantic import SecretStr

from app.core.logging import request_correlation_id
from app.services.structured_intake_llm import (
    Extraction,
    ProviderUnavailable,
    parse_structured_completion,
    structured_intake_approved,
    structured_request_body,
)
from app.services.structured_intake_llm import reviewed_issue as approved_fixture_issue
from app.workflow.contracts import ExtractionOutput, Language, ProposalOutput

TEXT_MODEL = "openai/gpt-oss-20b"
AUDIO_MODEL = "whisper-large-v3-turbo"
LanguageCode = Literal["en", "hi", "mr"]
FieldCode = Literal["locality", "taluka", "incident_date"]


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


class VoiceProvider(Protocol):
    @property
    def available(self) -> bool: ...

    def transcribe_fixture(
        self, data: bytes, language: LanguageCode, *, consent: bool, eligible_audio: bytes | None
    ) -> str: ...


class GroqLabProvider:
    """Explicit fictional injection. Never read a key for a test transport."""

    source = "fictional_transport"

    def __init__(self, *, credential: SecretStr | None = None, transport=None):
        self._credential = credential
        self._transport = transport
        self._usage = ContextVar("evaluation_token_counts", default=None)

    @property
    def last_usage(self):
        return self._usage.get()

    @property
    def available(self) -> bool:
        return bool(
            self._credential
            and self._credential.get_secret_value().strip()
            and isinstance(self._transport, httpx.MockTransport)
        )

    def _client_transport(self):
        return self._transport

    def _request(self, path, **kwargs):
        self._usage.set(None)
        if path not in ("chat/completions", "audio/transcriptions"):
            raise ProviderUnavailable("unsupported_operation")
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
                transport=self._client_transport(),
                headers=headers,
                timeout=8,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                with client.stream("POST", path, **kwargs) as response:
                    if response.status_code == 429:
                        raise ProviderUnavailable("rate_limited")
                    if response.status_code == 404:
                        raise ProviderUnavailable("unsupported_model")
                    if response.status_code != 200:
                        raise ProviderUnavailable("provider_unavailable")
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ProviderUnavailable("invalid_response")
                    body = bytearray()
                    for chunk in response.iter_raw():
                        if len(body) + len(chunk) > 32768:
                            raise ProviderUnavailable("invalid_response")
                        body.extend(chunk)
            result = json.loads(body)
            if isinstance(result, dict) and isinstance(result.get("usage"), dict):
                counts = {
                    k: result["usage"][k]
                    for k in ("prompt_tokens", "completion_tokens")
                    if type(result["usage"].get(k)) is int and 0 <= result["usage"][k] <= 131072
                }
                self._usage.set(counts or None)
            return result
        except httpx.TimeoutException:
            raise ProviderUnavailable("provider_unavailable") from None
        except (httpx.HTTPError, UnicodeError, ValueError, RecursionError):
            pass
        raise ProviderUnavailable("provider_unavailable")

    reviewed_issue = staticmethod(approved_fixture_issue)

    def extract_draft(
        self, language: Language, missing: ExtractionOutput, statement: str
    ) -> ExtractionOutput:
        result = self.structured(
            language, missing, approved_issue=self.reviewed_issue(language, statement)
        )
        return ExtractionOutput(missing=tuple(result.missing))

    def structured(
        self,
        language: Language,
        missing: ExtractionOutput,
        category: UUID | None = None,
        department: UUID | None = None,
        *,
        approved_issue: Literal["water_service"] | None = None,
    ) -> Extraction:
        if any(value is not None and type(value) is not UUID for value in (category, department)):
            raise ProviderUnavailable("projection_withheld")
        body, missing = structured_request_body(
            model=TEXT_MODEL,
            language=language,
            missing=missing,
            category=category,
            department=department,
            approved_issue=approved_issue,
            completion_limit_key="max_completion_tokens",
        )
        result = self._request("chat/completions", json=body)
        return parse_structured_completion(
            result,
            missing=missing,
            category=category,
            department=department,
            approved_issue=approved_issue,
        )

    def extract(self, language: Language, missing: ExtractionOutput) -> ExtractionOutput:
        result = self.structured(language, missing)
        return ExtractionOutput(missing=tuple(result.missing))

    def classify(
        self,
        language: Language,
        category: UUID,
        department: UUID,
        *,
        approved_issue: Literal["water_service"] | None = None,
    ) -> ProposalOutput:
        result = self.structured(
            language,
            ExtractionOutput(missing=()),
            category,
            department,
            approved_issue=approved_issue,
        )
        # No calibrated confidence exists. Current graph routes this response to human review.
        return ProposalOutput(
            category=result.category if result.reason == "matched" else None,
            department=result.department if result.reason == "matched" else None,
            confidence=None,
        )

    def transcribe_fixture(
        self, data: bytes, language: LanguageCode, *, consent: bool, eligible_audio: bytes | None
    ) -> str:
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


class GroqEvaluationProvider(GroqLabProvider):
    """Unbound evaluation adapter. No application factory creates this provider."""

    source = "groq"

    def __init__(self):
        super().__init__(credential=SecretStr(os.environ.get("GROQ_API_KEY", "")))

    @property
    def available(self) -> bool:
        # Local configuration only. A health probe would itself be an external call.
        return bool(
            os.environ.get("SAMADHAN_GROQ_EVALUATION") == "approved"
            and self._credential.get_secret_value().strip()
        )

    def _client_transport(self):
        return httpx.HTTPTransport(retries=0, trust_env=False)


class GroqIntakeProvider(GroqEvaluationProvider):
    """Citizen structured-intake adapter. Same bounded projection as the workflow graph."""

    source = "groq_intake"

    def __init__(self, *, credential: SecretStr | None = None, transport=None):
        if credential is not None or transport is not None:
            GroqLabProvider.__init__(
                self,
                credential=credential or SecretStr(os.environ.get("GROQ_API_KEY", "")),
                transport=transport,
            )
        else:
            super().__init__()

    def _client_transport(self):
        if isinstance(self._transport, httpx.MockTransport):
            return self._transport
        return super()._client_transport()

    @property
    def available(self) -> bool:
        if isinstance(self._transport, httpx.MockTransport):
            return bool(self._credential and self._credential.get_secret_value().strip())
        from app.services.agent_intake_llm import agent_intake_approved

        return bool(
            (structured_intake_approved() or agent_intake_approved())
            and self._credential.get_secret_value().strip()
        )
