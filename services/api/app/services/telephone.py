"""Unregistered Twilio form-webhook boundary for isolated simulations.

The configured URL is authoritative. Incoming caller phone numbers are never
account identifiers. This session only supports language selection and handoff.
"""

import base64
import hmac
import re
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID


class TelephoneSession:
    def __init__(self, call_sid: str, actor_id: UUID | None, *, verified_binding: bool):
        # Only trusted composition may supply an independently authenticated binding.
        if not re.fullmatch(r"CA[0-9a-fA-F]{32}", call_sid):
            raise ValueError("Invalid call identifier")
        self.call_sid = call_sid
        self.actor = actor_id if verified_binding is True and isinstance(actor_id, UUID) else None
        self.language = None
        self.state = "choose_language"
        self._lock = Lock()
        self._started = monotonic()
        self._seen: set[str] = set()

    def event(
        self,
        fields: dict[str, str],
        signature: str,
        *,
        trusted_url: str,
        auth_token: bytes,
        event: Literal["language", "handoff", "end"],
    ):
        # Restricted single-valued form subset; reject extensions until reviewed.
        if (
            not auth_token
            or set(fields) != {"CallSid", "SequenceNumber", "Digits", "Event"}
            or fields["Event"] != event
            or fields["CallSid"] != self.call_sid
            or any(type(v) is not str or len(v) > 64 for v in fields.values())
        ):
            raise ValueError("Invalid telephone event")
        signed = trusted_url + "".join(k + fields[k] for k in sorted(fields))
        expected = base64.b64encode(hmac.digest(auth_token, signed.encode(), "sha1")).decode()
        if not hmac.compare_digest(expected, signature):
            raise ValueError("Invalid telephone event")
        with self._lock:
            if (
                monotonic() - self._started > 300
                or fields["SequenceNumber"] != str(len(self._seen))
                or len(self._seen) >= 8
                or self.state == "ended"
            ):
                raise ValueError("Stale telephone event")
            if (
                event == "language"
                and self.state == "choose_language"
                and fields["Digits"] in ("1", "2", "3")
            ):
                self.language = {"1": "en", "2": "hi", "3": "mr"}[fields["Digits"]]
                self.state = "human_review"
            elif event == "handoff" and self.state == "human_review":
                self.state = "handoff_requested"
            elif event == "end":
                self.state = "ended"
            else:
                raise ValueError("Invalid telephone transition")
            self._seen.add(fields["SequenceNumber"])
            return self.state
