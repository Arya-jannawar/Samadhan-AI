"""Opt-in Langfuse trace export without complaint text or actor identifiers."""

from __future__ import annotations

import base64
import os
from datetime import UTC, datetime
from threading import Lock
from uuid import uuid4

import httpx

from app.workflow.contracts import Event

_lock = Lock()
_client: httpx.Client | None = None
_trace_id: str | None = None


def _enabled() -> bool:
    return bool(
        os.environ.get("LANGFUSE_PUBLIC_KEY")
        and os.environ.get("LANGFUSE_SECRET_KEY")
        and os.environ.get("LANGFUSE_HOST")
    )


def _client_or_none() -> httpx.Client | None:
    global _client
    if not _enabled():
        return None
    with _lock:
        if _client is None:
            host = os.environ["LANGFUSE_HOST"].rstrip("/")
            token = base64.b64encode(
                (
                    os.environ["LANGFUSE_PUBLIC_KEY"] + ":" + os.environ["LANGFUSE_SECRET_KEY"]
                ).encode()
            ).decode()
            _client = httpx.Client(
                base_url=host,
                headers={"Authorization": f"Basic {token}", "Content-Type": "application/json"},
                timeout=5.0,
            )
        return _client


def observe_workflow_event(event: Event) -> None:
    """Send a coarse workflow span to Langfuse when keys are configured."""
    client = _client_or_none()
    if client is None:
        return
    global _trace_id
    with _lock:
        if _trace_id is None:
            _trace_id = str(uuid4())
    started = datetime.now(UTC)
    body = {
        "batch": [
            {
                "id": str(uuid4()),
                "type": "span-create",
                "timestamp": started.isoformat().replace("+00:00", "Z"),
                "body": {
                    "traceId": _trace_id,
                    "name": f"workflow.{event.node}",
                    "startTime": started.isoformat().replace("+00:00", "Z"),
                    "metadata": {
                        "outcome": event.outcome,
                        "handoff": event.handoff,
                        "tool": event.tool or "",
                    },
                },
            }
        ]
    }
    try:
        client.post("/api/public/ingestion", json=body)
    except Exception:
        return


def public_trace_url() -> str | None:
    if not _enabled():
        return None
    host = os.environ["LANGFUSE_HOST"].rstrip("/")
    if _trace_id:
        return f"{host}/trace/{_trace_id}"
    return host