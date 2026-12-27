import json
import logging
from collections.abc import Mapping
from contextvars import ContextVar
from typing import Any

request_correlation_id: ContextVar[str | None] = ContextVar("request_correlation_id", default=None)

SENSITIVE_FIELD_NAMES = frozenset(
    {
        "complaint_text",
        "complaint",
        "body",
        "source_payload",
        "description",
        "transcript",
        "audio",
        "raw_audio",
        "provider_request",
        "provider_response",
        "recording",
        "password",
        "secret",
        "token",
        "api_key",
        "authorization",
    }
)


def redact_fields(values: Mapping[str, Any]) -> dict[str, Any]:
    def clean(value: Any) -> Any:
        if isinstance(value, Mapping):
            return redact_fields(value)
        if isinstance(value, (list, tuple)):
            return [clean(item) for item in value]
        return value

    result = {}
    for key, value in values.items():
        if key.lower() in SENSITIVE_FIELD_NAMES or any(
            part in key.lower() for part in ("password", "token", "secret", "api_key")
        ):
            result[key] = "[REDACTED]"
        else:
            result[key] = clean(value)
    return result


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "level": record.levelname,
                "logger": record.name,
                "event": getattr(record, "event_code", "log_event")
                if getattr(record, "event_code", "")
                in {
                    "registration_success",
                    "registration_failure",
                    "login_success",
                    "login_failure",
                    "invalid_token",
                    "disabled_account",
                    "authorization_allowed",
                    "authorization_denied",
                }
                else "log_event",
                "correlation_id": getattr(record, "correlation_id", None),
                "reason": getattr(record, "reason_code", None)
                if getattr(record, "reason_code", None)
                in {
                    "unknown_permission",
                    "inactive_or_missing_user",
                    "ownership_required",
                    "department_required",
                    "department_invalid",
                    "scope_incompatible",
                    "permission_granted",
                    "permission_denied",
                }
                else None,
            },
            default=str,
        )


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app")
    if not any(isinstance(existing.formatter, JsonFormatter) for existing in logger.handlers):
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
