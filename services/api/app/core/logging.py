import json
import logging
from collections.abc import Mapping
from typing import Any

SENSITIVE_FIELD_NAMES = frozenset({"complaint_text", "description", "transcript", "password", "secret", "token", "api_key"})


def redact_fields(values: Mapping[str, Any]) -> dict[str, Any]:
    result = {}
    for key, value in values.items():
        if key.lower() in SENSITIVE_FIELD_NAMES:
            result[key] = "[REDACTED]"
        elif isinstance(value, Mapping):
            result[key] = redact_fields(value)
        elif isinstance(value, list):
            result[key] = [redact_fields(item) if isinstance(item, Mapping) else item for item in value]
        else:
            result[key] = value
    return result


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({"level": record.levelname, "logger": record.name, "message": record.getMessage(), "correlation_id": getattr(record, "correlation_id", None)}, default=str)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=level, handlers=[handler], force=True)
