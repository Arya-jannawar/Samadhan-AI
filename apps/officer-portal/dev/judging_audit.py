"""Organizer-format projection of authoritative local audit records."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.v1.casework import Actor, Sessions, private
from app.core.errors import DomainError
from app.models import AuditEvent, Grievance
from app.services import casework
from app.services.authorization import authorize

router = APIRouter(prefix="/casework", dependencies=[Depends(private)])
TOOLS = ("advisory.infer", "receipt.issue", "routing.fulfill")


@router.get("/departments/{dep}/cases/{gid}/automation-audit")
def automation(dep: UUID, gid: UUID, actor: Actor, sessions: Sessions):
    with casework.transaction(sessions) as db:
        if not authorize(db, actor.id, "audit.read").allowed:
            raise DomainError("forbidden", "Audit permission required", 403)
        if (
            db.scalar(casework.visible(db, actor.id, str(dep)).where(Grievance.id == str(gid)))
            is None
        ):
            raise casework.hidden()
        query = (
            select(AuditEvent)
            .where(
                AuditEvent.actor_type == "SYSTEM",
                AuditEvent.target_type == "grievance",
                AuditEvent.target_id == str(gid),
                AuditEvent.action.in_(TOOLS),
            )
            .order_by(AuditEvent.created_at.desc(), AuditEvent.id)
            .limit(20)
        )
        return [
            dict(
                actor="AI_SYSTEM",
                source_actor=e.actor_type,
                receipt=e.id,
                record=e.target_id,
                timestamp=e.created_at,
                tool=e.action,
                reason=e.reason_code,
                outcome=e.outcome,
                correlation=e.correlation_id,
                model=e.model_id,
                confidence=e.confidence,
                execution="local_inference"
                if e.action == "advisory.infer"
                else "deterministic_fulfillment",
            )
            for e in db.scalars(query)
        ]
