"""Role-checked controls for live policy/schema snapshots and simulated time."""

import csv
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.v1.casework import Actor, Sessions, private
from app.models import AuditEvent, Grievance
from app.models.casework import CaseMandate
from app.models.department_task import DepartmentTask
from app.models.field_review import FieldReview
from app.services import casework as cases
from app.services import live_cases as live
from app.services.authorization import authorize
from app.services.live_policy import INVALID, read_policy, valid

router = APIRouter(prefix="/live", dependencies=[Depends(private)])


def _coordinator(db, actor_id: str) -> None:
    if not all(
        authorize(db, actor_id, p).allowed for p in ("system.manage_configuration", "audit.read")
    ):
        raise cases.hidden()


def _ensure_initialized(db, sessions) -> live.Snapshot:
    db.info["live_policy"] = True
    snap = live.active(db)
    if snap is None:
        try:
            live.activate(db, read_policy("V1"), "system_init")
        except (OSError, ValueError):
            db.add(
                live.Snapshot(
                    version="V1",
                    policy={"categories": {}},
                    activated=datetime.now(UTC).isoformat(),
                    actor="system_init",
                    offset=0,
                )
            )
            db.flush()
        snap = live.active(db)
    return snap


def _sweep(db, snapshot: live.Snapshot) -> None:
    now = live.clock(snapshot)
    for work, status in db.execute(
        select(live.Work, Grievance.status).join(Grievance, Grievance.id == live.Work.grievance)
    ):
        work.tick(db, now, status)
    db.flush()


@router.get("")
def board(actor: Actor, sessions: Sessions):
    live.Lab.metadata.create_all(sessions.kw["bind"])
    with cases.transaction(sessions, write=True) as db:
        _coordinator(db, actor.id)
        snapshot = _ensure_initialized(db, sessions)
        return dict(
            version=snapshot.version,
            offset=snapshot.offset,
            now=live.clock(snapshot),
            invalid=INVALID,
            log=[
                dict(version=s.version, at=s.activated)
                for s in db.scalars(select(live.Snapshot).order_by(live.Snapshot.version))
            ],
            items=[
                dict(
                    id=g.id,
                    routed=bool(g.department_id),
                    reference=g.reference,
                    status=g.status,
                    submitted=g.created_at,
                    **w.view(),
                )
                for w, g in db.execute(
                    select(live.Work, Grievance)
                    .join(Grievance, Grievance.id == live.Work.grievance)
                    .order_by(Grievance.created_at.desc())
                )
            ],
        )


@router.post("/activate/{version}")
def activate(version: str, actor: Actor, sessions: Sessions, invalid: str | None = None):
    live.Lab.metadata.create_all(sessions.kw["bind"])
    with cases.transaction(sessions, write=True) as db:
        _coordinator(db, actor.id)
        _ensure_initialized(db, sessions)
        try:
            policy = read_policy(version, invalid)
            live.activate(db, policy, actor.id)
        except ValueError as error:
            db.rollback()
            return {"message": str(error)}
        except (csv.Error, OSError):
            db.rollback()
            return {"message": "Unreadable policy package"}
        return {"message": live.active(db).version + " active"}


class Clock(BaseModel):
    offset: int = Field(strict=True, ge=0, le=87600)


@router.post("/clock")
def advance(body: Clock, actor: Actor, sessions: Sessions):
    live.Lab.metadata.create_all(sessions.kw["bind"])
    with cases.transaction(sessions, write=True) as db:
        _coordinator(db, actor.id)
        snapshot = _ensure_initialized(db, sessions)
        if body.offset < snapshot.offset:
            raise cases.conflict()
        snapshot.offset = body.offset
        _sweep(db, snapshot)
        return {"message": "Timers checked"}


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str
    answers: dict[str, str | bool | int] = Field(max_length=8)


@router.post("/mine/{gid}")
def reply(gid: UUID, body: Reply, actor: Actor, sessions: Sessions):
    live.Lab.metadata.create_all(sessions.kw["bind"])
    with cases.transaction(sessions, write=True) as db:
        row = cases.citizen_case(db, actor.id, str(gid))
        snapshot = _ensure_initialized(db, sessions)
        work = live.current(db, row.id)
        if not work or body.version != snapshot.version or row.status in ("resolved", "closed"):
            raise cases.conflict()
        questions = {f["field_id"]: f for f in work.rule["missing"]}
        if not body.answers or any(
            k not in questions or not valid(questions[k], v) or len(str(v)) > 500
            for k, v in body.answers.items()
        ):
            raise cases.conflict()
        work.answers = {**work.answers, **body.answers}
        live.refresh(
            db, row, snapshot, work.rule["code"], live.clock(snapshot), "Citizen supplied details"
        )
        return {"saved": True}


@router.get("/inbox")
def inbox(actor: Actor, sessions: Sessions):
    """Only identifiers and actions already visible to this officer."""
    live.Lab.metadata.create_all(sessions.kw["bind"])
    with cases.transaction(sessions, write=True) as db:
        _ensure_initialized(db, sessions)
        result = []
        senior = authorize(db, actor.id, "system.manage_configuration").allowed
        for work, row in db.execute(
            select(live.Work, Grievance)
            .join(Grievance, Grievance.id == live.Work.grievance)
            .where(Grievance.status.notin_(("resolved", "closed")))
        ):
            if (
                not row.department_id
                or not authorize(
                    db, actor.id, "grievance.read_department", department_id=row.department_id
                ).allowed
            ):
                continue
            if not db.scalar(
                cases.visible(db, actor.id, row.department_id).where(Grievance.id == row.id)
            ):
                continue
            if work.assignee == actor.id:
                reason = work.owner
                if work.view()["urgent"]:
                    reason += " · urgent reply outstanding"
                result.append(
                    dict(
                        reference=row.reference,
                        department=row.department_id,
                        id=row.id,
                        reason=reason,
                        deadline=work.deadline,
                    )
                )
            if senior:
                review = db.scalar(
                    select(FieldReview)
                    .where(
                        FieldReview.grievance_id == row.id, FieldReview.case_version == row.version
                    )
                    .order_by(FieldReview.created_at.desc())
                    .limit(1)
                )
                if review and not db.get(live.Verdict, review.id):
                    result.append(
                        dict(
                            reference=row.reference,
                            department=row.department_id,
                            id=row.id,
                            reason="Field evidence needs review",
                            deadline=work.deadline,
                        )
                    )
        for task in db.scalars(
            select(DepartmentTask).where(
                DepartmentTask.owner_id == actor.id, DepartmentTask.status == "intervention"
            )
        ):
            if authorize(
                db, actor.id, "grievance.update_department", department_id=task.department_id
            ).allowed:
                result.append(
                    dict(
                        reference=task.kind.replace("_", " "),
                        department=task.department_id,
                        id=None,
                        reason="Transfer loop stopped · senior review required",
                        deadline=task.deadline,
                    )
                )
        return result


class Verification(BaseModel):
    approved: bool = Field(strict=True)


@router.post("/verify/{rid}")
def verify(rid: UUID, body: Verification, actor: Actor, sessions: Sessions):
    live.Lab.metadata.create_all(sessions.kw["bind"])
    with cases.transaction(sessions, write=True) as db:
        _coordinator(db, actor.id)
        snapshot = _ensure_initialized(db, sessions)
        review = db.get(FieldReview, str(rid))
        if not review or db.get(AuditEvent, review.audit_id).actor_id == actor.id:
            raise cases.hidden()
        row = db.get(Grievance, review.grievance_id)
        if not row.department_id or not db.scalar(
            cases.visible(db, actor.id, row.department_id).where(Grievance.id == row.id)
        ):
            raise cases.hidden()
        if (
            row.version != review.case_version
            or db.get(live.Verdict, review.id)
            or (body.approved and review.observations["exact_reuse"])
        ):
            raise cases.conflict()
        now = live.clock(snapshot)
        db.add(
            live.Verdict(
                review=review.id, actor=actor.id, approved=body.approved, at=now.isoformat()
            )
        )
        work = live.current(db, row.id)
        if work:
            work.record(now, "Evidence reviewed" if body.approved else "Further evidence requested")
        return {"saved": True}


@router.post("/mandates/{gid}")
def protect(gid: UUID, actor: Actor, sessions: Sessions):
    live.Lab.metadata.create_all(sessions.kw["bind"])
    with cases.transaction(sessions, write=True) as db:
        _coordinator(db, actor.id)
        snapshot = _ensure_initialized(db, sessions)
        work = live.current(db, str(gid))
        row = db.get(Grievance, str(gid))
        if (
            not work
            or not work.rule["protected"]
            or not row.department_id
            or row.status in ("resolved", "closed")
        ):
            raise cases.hidden()
        for member in db.scalars(select(live.Roster)):
            if (
                member.actor == row.owner_id
                or not authorize(
                    db, member.actor, "grievance.update_department", department_id=row.department_id
                ).allowed
            ):
                raise cases.hidden()
            for permission in (cases.SENSITIVE, cases.HIDDEN):
                if not db.get(CaseMandate, (member.actor, row.id, row.department_id, permission)):
                    db.add(
                        CaseMandate(
                            actor_id=member.actor,
                            grievance_id=row.id,
                            department_id=row.department_id,
                            permission=permission,
                        )
                    )
        work.record(
            live.clock(snapshot), "Coordinator granted protected review to duty roster"
        )
        return {"message": "Protected review authorized for this case"}
