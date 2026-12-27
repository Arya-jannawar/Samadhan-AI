"""Fictional lab composition only. No endpoint accepts a provider, destination or tool name."""

import secrets
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.v1.casework import Actor, Sessions, private
from app.core.errors import DomainError
from app.models import Category, Grievance
from app.models.automation import ActionProposal, DeliveryAttempt, NotificationEvent
from app.services import casework as cases
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.mock_delivery import DESTINATION, SimulatedReceiver, envelope
from app.workflow.contracts import CaseTool

router = APIRouter(prefix="/automation", dependencies=[Depends(private)])
receiver = SimulatedReceiver(secrets.token_bytes(32))


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: CaseTool
    target_id: UUID | None = None
    version: int = Field(strict=True, ge=1)
    request_id: UUID


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    expected_version: int = Field(strict=True, ge=1)
    resolution_note: str | None = Field(default=None, min_length=1, max_length=2000)


def scoped(db, actor, dep, gid):
    row = db.scalar(cases.visible(db, actor, dep).where(Grievance.id == gid))
    if row is None:
        raise cases.hidden()
    return row


def permitted(db, actor, dep, row, kind, version, target_id=None):
    if row.version != version:
        raise cases.conflict()
    if kind in ("route", "assign"):
        permission = (
            "department.manage_assignments" if kind == "assign" else "grievance.update_department"
        )
        if (
            row.status not in cases.ALLOWED[kind]
            or not authorize(db, actor, permission, department_id=dep).allowed
        ):
            raise cases.hidden()
        if not target_id:
            raise cases.conflict()
        if kind == "assign":
            if (
                row.department_id != dep
                or not authorize(
                    db, target_id, "grievance.update_department", department_id=dep
                ).allowed
            ):
                raise cases.hidden()
            if db.scalar(cases.visible(db, target_id, dep).where(Grievance.id == row.id)) is None:
                raise cases.hidden()
        else:
            cat = db.get(Category, target_id)
            if row.department_id is not None or cat is None or cat.responsible_department_id != dep:
                raise cases.hidden()
            cases.require_target_policy(db, actor, row, cat)
        return
    if target_id is not None or row.department_id != dep:
        raise cases.hidden()
    if not authorize(db, actor, "grievance.update_department", department_id=dep).allowed:
        raise cases.hidden()
    assignment = cases.latest(db, row.id, "assign")
    if not assignment or (assignment.assignee_id, assignment.department_id) != (actor, dep):
        raise cases.hidden()
    if row.version != version or row.status not in (
        {"in_progress"} if kind == "work_order" else cases.ALLOWED[kind]
    ):
        raise cases.conflict()


def eligible_suggestion(db, actor, dep, row, kind):
    try:
        permitted(db, actor, dep, row, kind, row.version)
    except DomainError:
        return False
    return True


def view(p):
    return dict(
        id=p.id,
        kind=p.kind,
        state=p.state,
        version=p.version,
        simulated=p.kind == "work_order",
        target_id=p.target_id,
        description_code="inspect_reported_issue" if p.kind == "work_order" else None,
        correlation_id=p.correlation_id,
    )


def record(db, actor, gid, action, reason, correlation):
    return append_audit(
        db, AuditInput("HUMAN", actor, action, "grievance", gid, "succeeded", reason, correlation)
    )


@router.post("/departments/{department}/cases/{case}/proposals")
def propose(
    department: UUID, case: UUID, cmd: Proposal, actor: Actor, sessions: Sessions, request: Request
):
    dep, gid = str(department), str(case)
    with cases.transaction(sessions, write=True) as db:
        row = scoped(db, actor.id, dep, gid)
        target = str(cmd.target_id) if cmd.target_id else None
        permitted(db, actor.id, dep, row, cmd.kind, cmd.version, target)
        old = db.scalar(
            select(ActionProposal).where(
                ActionProposal.actor_id == actor.id,
                ActionProposal.request_id == str(cmd.request_id),
            )
        )
        if old:
            if (gid, dep, cmd.kind, cmd.version, target) != (
                old.grievance_id,
                old.department_id,
                old.kind,
                old.version,
                old.target_id,
            ):
                raise cases.conflict()
            return view(old)
        correlation = request.state.correlation_id
        record(db, actor.id, gid, "agent.propose", "proposal_recorded", correlation)
        p = ActionProposal(
            actor_id=actor.id,
            grievance_id=gid,
            department_id=dep,
            kind=cmd.kind,
            target_id=target,
            version=cmd.version,
            request_id=str(cmd.request_id),
            state="awaiting_approval",
            correlation_id=correlation,
        )
        db.add(p)
        db.flush()
        return view(p)


@router.post("/departments/{department}/cases/{case}/proposals/{proposal}")
def review(
    department: UUID,
    case: UUID,
    proposal: UUID,
    cmd: Verdict,
    actor: Actor,
    sessions: Sessions,
    request: Request,
):
    dep, gid = str(department), str(case)
    with cases.transaction(sessions, write=True) as db:
        row = scoped(db, actor.id, dep, gid)
        p = db.get(ActionProposal, str(proposal))
        if not p or (p.actor_id, p.grievance_id, p.department_id) != (actor.id, gid, dep):
            raise cases.hidden()
        if p.version != cmd.expected_version or p.state != "awaiting_approval":
            raise cases.conflict()
        permitted(db, actor.id, dep, row, p.kind, p.version, p.target_id)
        approved = cmd.decision == "approve"
        if bool(cmd.resolution_note) != (approved and p.kind in ("route", "resolve")):
            raise cases.conflict()
        if approved and p.kind != "work_order":
            action = cases.Command(
                action=p.kind,
                confirmed=True,
                version=p.version,
                note=cmd.resolution_note,
                category=p.target_id if p.kind == "route" else None,
                officer=p.target_id if p.kind == "assign" else None,
            )
            cases.apply_change(db, actor.id, gid, dep, action, request.state.correlation_id)
        audit = record(
            db,
            actor.id,
            gid,
            "agent.review",
            "human_approved" if approved else "human_rejected",
            request.state.correlation_id,
        )
        p.state = "succeeded" if approved else "rejected"
        p.audit_id = audit.id
        db.flush()
        return view(p)


def notifications(db, gid, scope):
    rows = db.scalars(
        select(NotificationEvent)
        .where(NotificationEvent.grievance_id == gid, scope)
        .order_by(NotificationEvent.created_epoch.desc(), NotificationEvent.id)
        .limit(25)
    )
    result = []
    for event in rows:
        attempt = db.scalar(
            select(DeliveryAttempt)
            .where(DeliveryAttempt.event_id == event.id)
            .order_by(DeliveryAttempt.attempt.desc())
            .limit(1)
        )
        result.append(
            dict(id=event.id, kind=event.kind, status=attempt.status if attempt else "pending")
        )
    return result


@router.get("/mine/{case}/notifications")
def mine(case: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        cases.citizen_case(db, actor.id, str(case))
        return notifications(db, str(case), NotificationEvent.recipient_id == actor.id)


@router.get("/departments/{department}/cases/{case}")
def overview(department: UUID, case: UUID, actor: Actor, sessions: Sessions, request: Request):
    with cases.transaction(sessions) as db:
        row = scoped(db, actor.id, str(department), str(case))
        proposals = db.scalars(
            select(ActionProposal)
            .where(
                ActionProposal.grievance_id == row.id,
                ActionProposal.actor_id == actor.id,
                ActionProposal.department_id == str(department),
            )
            .order_by(ActionProposal.id)
            .limit(25)
        )
        return dict(
            proposals=[view(p) for p in proposals],
            notifications=notifications(
                db, row.id, NotificationEvent.department_id == str(department)
            ),
            suggested=[
                kind
                for kind in ("work_order", "start", "resolve")
                if eligible_suggestion(db, actor.id, str(department), row, kind)
            ],
            provider="fictional_transport"
            if getattr(request.app.state, "voice_provider", None)
            else "disabled",
        )


@router.post("/departments/{department}/cases/{case}/notifications/{event}/simulate")
def deliver(department: UUID, case: UUID, event: UUID, actor: Actor, sessions: Sessions):
    dep, gid = str(department), str(case)
    with cases.transaction(sessions, write=True) as db:
        scoped(db, actor.id, dep, gid)
        if not authorize(db, actor.id, "department.manage_assignments", department_id=dep).allowed:
            raise cases.hidden()
        item = db.get(NotificationEvent, str(event))
        if not item or (item.grievance_id, item.department_id) != (gid, dep):
            raise cases.hidden()
        previous = list(
            db.scalars(select(DeliveryAttempt).where(DeliveryAttempt.event_id == item.id))
        )
        if len(previous) >= 3 or any(a.status == "simulated" for a in previous):
            raise cases.conflict()
        payload = envelope(item)
        try:
            receiver.receive(db, item, DESTINATION, payload, receiver.signature(payload))
        except ValueError:
            db.add(DeliveryAttempt(event_id=item.id, attempt=len(previous) + 1, status="failed"))
            return {"status": "failed"}
        return {"status": "simulated"}
