"""Live structured-intake providers: OpenAI primary, Groq fallback."""

import json
import os
from contextvars import ContextVar
from typing import Literal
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
from app.services.voice_provider import GroqIntakeProvider, GroqLabProvider
from app.workflow.contracts import ExtractionOutput, Language

OPENAI_BASE = "https://api.openai.com/v1/"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"


class OpenAIIntakeProvider:
    """OpenAI chat-completions adapter for bounded structured intake."""

    source = "openai_intake"

    def __init__(self, *, credential: SecretStr | None = None, transport=None):
        self._credential = credential or SecretStr(os.environ.get("OPENAI_API_KEY", ""))
        self._transport = transport
        self._last_source = self.source

    @property
    def available(self) -> bool:
        key = self._credential.get_secret_value().strip()
        if isinstance(self._transport, httpx.MockTransport):
            return bool(key)
        from app.services.agent_intake_llm import agent_intake_approved

        return bool((structured_intake_approved() or agent_intake_approved()) and key)

    def _model(self) -> str:
        return os.environ.get("OPENAI_INTAKE_MODEL", DEFAULT_OPENAI_MODEL).strip() or DEFAULT_OPENAI_MODEL

    def _client_transport(self):
        if isinstance(self._transport, httpx.MockTransport):
            return self._transport
        return httpx.HTTPTransport(retries=0, trust_env=False)

    def _post_chat(self, body: dict) -> dict:
        if not self.available:
            raise ProviderUnavailable("provider_disabled")
        headers = {
            "Authorization": "Bearer " + self._credential.get_secret_value(),
            "Accept-Encoding": "identity",
        }
        correlation = request_correlation_id.get()
        if correlation:
            headers["X-Request-ID"] = correlation
        try:
            with httpx.Client(
                base_url=OPENAI_BASE,
                transport=self._client_transport(),
                headers=headers,
                timeout=8,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                with client.stream("POST", "chat/completions", json=body) as response:
                    if response.status_code == 429:
                        raise ProviderUnavailable("rate_limited")
                    if response.status_code == 404:
                        raise ProviderUnavailable("unsupported_model")
                    if response.status_code != 200:
                        raise ProviderUnavailable("provider_unavailable")
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ProviderUnavailable("invalid_response")
                    raw = bytearray()
                    for chunk in response.iter_raw():
                        if len(raw) + len(chunk) > 32768:
                            raise ProviderUnavailable("invalid_response")
                        raw.extend(chunk)
            return json.loads(raw)
        except httpx.TimeoutException:
            raise ProviderUnavailable("provider_unavailable") from None
        except ProviderUnavailable:
            raise
        except (httpx.HTTPError, UnicodeError, ValueError, RecursionError):
            pass
        raise ProviderUnavailable("provider_unavailable")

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
            model=self._model(),
            language=language,
            missing=missing,
            category=category,
            department=department,
            approved_issue=approved_issue,
            completion_limit_key="max_tokens",
        )
        result = self._post_chat(body)
        self._last_source = self.source
        return parse_structured_completion(
            result,
            missing=missing,
            category=category,
            department=department,
            approved_issue=approved_issue,
        )


class FallbackIntakeProvider:
    """Try OpenAI first; on failure or disablement, use Groq."""

    def __init__(self, primary: OpenAIIntakeProvider, fallback: GroqIntakeProvider):
        self._primary = primary
        self._fallback = fallback
        self._last_source = ContextVar("structured_provider_source", default=primary.source)

    @property
    def source(self):
        return self._last_source.get()

    @property
    def available(self) -> bool:
        return self._primary.available or self._fallback.available

    def structured(
        self,
        language: Language,
        missing: ExtractionOutput,
        category: UUID | None = None,
        department: UUID | None = None,
        *,
        approved_issue: Literal["water_service"] | None = None,
    ) -> Extraction:
        errors: list[ProviderUnavailable] = []
        if self._primary.available:
            try:
                result = self._primary.structured(
                    language,
                    missing,
                    category,
                    department,
                    approved_issue=approved_issue,
                )
                self._last_source.set(self._primary.source)
                return result
            except ProviderUnavailable as exc:
                errors.append(exc)
        if self._fallback.available:
            try:
                result = self._fallback.structured(
                    language,
                    missing,
                    category,
                    department,
                    approved_issue=approved_issue,
                )
                self._last_source.set(self._fallback.source)
                return result
            except ProviderUnavailable as exc:
                errors.append(exc)
        if errors:
            raise errors[-1]
        raise ProviderUnavailable("provider_disabled")


def resolve_intake_provider(intake_provider=None):
    if intake_provider is not None:
        return intake_provider
    primary = OpenAIIntakeProvider()
    fallback = GroqIntakeProvider()
    if primary.available and fallback.available:
        return FallbackIntakeProvider(primary, fallback)
    if primary.available:
        return primary
    if fallback.available:
        return fallback
    return None


def lab_mock_allowed(provider) -> bool:
    if isinstance(provider, GroqLabProvider):
        return type(provider) is GroqLabProvider and provider.available
    if isinstance(provider, OpenAIIntakeProvider):
        return provider.available
    return bool(provider and getattr(provider, "available", False))