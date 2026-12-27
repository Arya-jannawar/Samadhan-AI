"""In-process delivery only. A transaction owns mock receipt and delivery attempt."""

import hashlib
import hmac
import json
import time
from contextvars import ContextVar
from uuid import UUID, uuid4

from sqlalchemy import select

from app.models import Grievance
from app.models.automation import DeliveryAttempt, NotificationEvent

lab_notifications = ContextVar("lab_notifications", default=False)
DESTINATION = "in_process_simulator"


def enqueue(db, gid, kind, source_id, correlation):
    if not lab_notifications.get():
        return
    row = db.get(Grievance, gid)
    if row is None or not row.owner_id:
        raise ValueError("Notification recipient unavailable")
    db.add(
        NotificationEvent(
            grievance_id=gid,
            recipient_id=row.owner_id,
            department_id=row.department_id,
            kind=kind,
            source_id=source_id,
            correlation_id=correlation or str(uuid4()),
            created_epoch=int(time.time()),
        )
    )


def envelope(event):
    return json.dumps(
        dict(
            schema_version=1,
            event_id=str(UUID(event.id)),
            event_type=event.kind,
            timestamp=event.created_epoch,
            correlation_id=event.correlation_id,
        ),
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


class SimulatedReceiver:
    def __init__(self, secret: bytes):
        if len(secret) < 32:
            raise ValueError("Invalid simulator configuration")
        self._key = secret

    def signature(self, payload):
        return hmac.digest(self._key, payload, hashlib.sha256)

    def receive(self, db, event, destination, payload, signature):
        if (
            destination != DESTINATION
            or payload != envelope(event)
            or not hmac.compare_digest(self.signature(payload), signature)
        ):
            raise ValueError("Invalid simulated delivery")
        previous = list(
            db.scalars(select(DeliveryAttempt).where(DeliveryAttempt.event_id == event.id))
        )
        if any(a.status == "simulated" for a in previous) or len(previous) >= 3:
            raise ValueError("Delivery already finalized")
        db.add(DeliveryAttempt(event_id=event.id, attempt=len(previous) + 1, status="simulated"))
        db.flush()
