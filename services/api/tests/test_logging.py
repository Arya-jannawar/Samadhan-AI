import logging

from app.core.logging import JsonFormatter, configure_logging, redact_fields


def test_recursive_redaction_and_safe_log_messages():
    payload = {
        "Password": "fictional",
        "nested": [
            [
                {
                    "API_KEY": "fictional",
                    "secret": "fictional",
                    "transcript": "fictional",
                    "complaint_text": "fictional",
                    "access_token": "fictional",
                }
            ]
        ],
    }
    assert "fictional" not in str(redact_fields(payload))
    record = logging.LogRecord(
        "app", logging.ERROR, __file__, 1, "fictional complaint or credential", (), None
    )
    assert "fictional" not in JsonFormatter().format(record)
    configure_logging("INFO")
    assert any(
        isinstance(handler.formatter, JsonFormatter)
        for handler in logging.getLogger("app").handlers
    )
