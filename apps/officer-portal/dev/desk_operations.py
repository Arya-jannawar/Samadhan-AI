"""Local desk projections. Case content always uses the existing case visibility policy."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import func, select

from app.api.v1.casework import Actor, Limit, Offset, Sessions, private
from app.api.v1.workflows import Engine
from app.core.errors import DomainError
from app.models import (
    Category,
    Department,
    Grievance,
    GrievanceDraft,
    GrievanceStatusEvent,
    User,
    UserRole,
)
from app.models.casework import CaseMandate, IntakeReferral
from app.models.department_task import DepartmentTask, DepartmentTaskEvent
from app.models.duplicates import DuplicateGroup, DuplicateMember
from app.models.sla import SlaAdjustment, SlaAlert, SlaClock
from app.services import casework as cases, department_tasks as tasks
from app.services import live_cases as live
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.duplicates import DuplicateService

router = APIRouter(prefix="/casework", dependencies=[Depends(private)])


def coordinator(db, actor):
    if not all(
        authorize(db, actor, p).allowed for p in ("system.manage_configuration", "audit.read")
    ):
        raise cases.hidden()


def sealed_cases():
    return (
        select(Grievance)
        .join(GrievanceDraft, Grievance.source_draft_id == GrievanceDraft.id)
        .where(
            Grievance.department_id.is_(None),
            Grievance.status == "awaiting_human_review",
            GrievanceDraft.state == "confirmed",
            GrievanceDraft.owner_id == Grievance.owner_id,
            GrievanceDraft.confirmed_by_id == Grievance.owner_id,
        )
    )


@router.get("/intake")
def intake(actor: Actor, sessions: Sessions, limit: Limit = 25, offset: Offset = 0):
    with cases.transaction(sessions) as db:
        coordinator(db, actor.id)
        rows = db.scalars(
            sealed_cases().order_by(Grievance.created_at, Grievance.id).limit(limit).offset(offset)
        )

        def requested_department(gid):
            return db.scalar(
                select(Department.external_id)
                .join(IntakeReferral, IntakeReferral.department_id == Department.id)
                .where(IntakeReferral.grievance_id == gid)
            )

        return [
            dict(
                requested_department=requested_department(r.id),
                id=r.id,
                reference=r.reference,
                version=r.version,
                submitted=r.created_at,
                delegated=bool(
                    db.scalar(
                        select(CaseMandate.actor_id)
                        .where(
                            CaseMandate.grievance_id == r.id,
                            CaseMandate.permission == cases.INITIAL,
                        )
                        .limit(1)
                    )
                ),
            )
            for r in rows
        ]


@router.get("/mine/{gid}/referral")
def referral_options(gid: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        row = cases.citizen_case(db, actor.id, str(gid))
        saved = db.get(IntakeReferral, row.id)
        open_review = (
            row.status == "awaiting_human_review"
            and not row.department_id
            and not saved
            and not db.scalar(
                select(CaseMandate.actor_id).where(CaseMandate.grievance_id == row.id).limit(1)
            )
        )
        options = (
            db.execute(
                select(Category, Department)
                .join(Department, Department.id == Category.responsible_department_id)
                .order_by(Department.external_id, Category.external_id)
            )
            if open_review
            else []
        )
        snapshot=live.active(db)
        def label(category,department):
            if snapshot and category.external_id in snapshot.policy["categories"]:
                rule=live.evaluate(snapshot.policy,category.external_id,row.taluka,live.clock(snapshot),{})
                return f"{category.external_id} · {category.source_payload['subcategory']} / {rule['department']} · {rule['name']}"
            return f"{department.external_id} · {department.name} / {category.source_payload.get('subcategory') or category.name}"
        return dict(
            selected=saved.category_id if saved else None,
            options=[
                dict(
                    id=c.id,
                    label=label(c,d),
                )
                for c, d in options
            ],
        )


class Referral(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: UUID
    version: int = Field(gt=0)
    consent: StrictBool


@router.post("/mine/{gid}/referral")
def refer(gid: UUID, body: Referral, actor: Actor, sessions: Sessions, request: Request):
    with cases.transaction(sessions, write=True) as db:
        row = cases.citizen_case(db, actor.id, str(gid))
        if (
            not body.consent
            or row.version != body.version
            or row.department_id
            or row.status != "awaiting_human_review"
            or db.get(IntakeReferral, row.id)
            or db.scalar(
                select(CaseMandate.actor_id).where(CaseMandate.grievance_id == row.id).limit(1)
            )
        ):
            raise cases.conflict()
        category = db.get(Category, str(body.category))
        if not category:
            raise cases.hidden()
        snapshot=live.active(db)
        if snapshot and category.external_id in snapshot.policy["categories"]:
            live.refresh(db,row,snapshot,category.external_id,live.clock(snapshot),"Citizen service referral")
        audit = append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor.id,
                "case.refer",
                "grievance",
                row.id,
                "succeeded",
                "citizen_catalog_referral",
                request.state.correlation_id,
            ),
        )
        db.add(
            IntakeReferral(
                grievance_id=row.id,
                category_id=category.id,
                department_id=live.effective_department(db,category,row.taluka),
                audit_id=audit.id,
            )
        )
        return {"recorded": True}


@router.get("/intake-reviewers")
def reviewers(actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        coordinator(db, actor.id)
        rows = db.execute(
            select(User, Department)
            .select_from(UserRole)
            .join(User, User.id == UserRole.user_id)
            .join(Department, Department.id == UserRole.department_id)
            .where(User.is_active.is_(True), User.id != actor.id)
            .distinct()
            .order_by(Department.external_id, User.display_name)
        )
        return [
            dict(
                officer=u.id,
                department=d.id,
                label=f"{d.external_id} · {d.name} / {u.display_name}",
            )
            for u, d in rows
            if authorize(db, u.id, "department.manage_assignments", department_id=d.id).allowed
            and authorize(db, u.id, "grievance.update_department", department_id=d.id).allowed
        ]


class Delegation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(gt=0)
    department: UUID
    officer: UUID
    protected_review: StrictBool


@router.post("/intake/{gid}/delegate")
def delegate(gid: UUID, body: Delegation, actor: Actor, sessions: Sessions, request: Request):
    with cases.transaction(sessions, write=True) as db:
        coordinator(db, actor.id)
        row = db.scalar(sealed_cases().where(Grievance.id == str(gid)))
        if row is None:
            raise cases.hidden()
        dep, officer = str(body.department), str(body.officer)
        referral = db.get(IntakeReferral, row.id)
        if referral and dep != referral.department_id:
            raise cases.conflict()
        reviewer = db.get(User, officer)
        if (
            not body.protected_review
            or officer in (actor.id, row.owner_id)
            or actor.id == row.owner_id
            or not reviewer
            or not reviewer.is_active
            or not all(
                authorize(db, officer, p, department_id=dep).allowed
                for p in (
                    "department.manage_assignments",
                    "grievance.update_department",
                    "grievance.read_department",
                )
            )
        ):
            raise cases.hidden()
        if row.version != body.version or db.scalar(
            select(CaseMandate.actor_id).where(CaseMandate.grievance_id == row.id).limit(1)
        ):
            raise cases.conflict()
        for permission in (cases.INITIAL, cases.SENSITIVE, cases.HIDDEN):
            db.add(
                CaseMandate(
                    actor_id=officer, department_id=dep, grievance_id=row.id, permission=permission
                )
            )
        append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor.id,
                "case.delegate",
                "grievance",
                row.id,
                "succeeded",
                "protected_review_delegated",
                request.state.correlation_id,
            ),
        )
        return {"delegated": True}


@router.get("/department-totals")
def department_totals(actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        departments = db.scalars(
            select(Department)
            .join(UserRole, UserRole.department_id == Department.id)
            .where(UserRole.user_id == actor.id)
            .distinct()
            .order_by(Department.external_id)
        )
        result = []
        for department in departments:
            if authorize(
                db, actor.id, "grievance.read_department", department_id=department.id
            ).allowed:
                scope = cases.visible(db, actor.id, department.id).subquery()
                result.append(
                    dict(
                        code=department.external_id,
                        department=department.name,
                        count=db.scalar(select(func.count()).select_from(scope)),
                    )
                )
        return result


@router.get("/departments/{dep}/analytics")
def analytics(dep: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        visible = cases.visible(db, actor.id, str(dep)).subquery()
        ids = select(visible.c.id)

        def counts(column, query):
            return dict(db.execute(query.group_by(column)).all())

        status = counts(
            visible.c.status, select(visible.c.status, func.count()).select_from(visible)
        )
        priority = func.coalesce(
            SlaClock.policy["priority"].as_string(),
            Category.source_payload["default_priority"].as_string(),
            "Unknown",
        )
        priorities = counts(
            priority,
            select(priority, func.count())
            .select_from(visible)
            .outerjoin(SlaClock, SlaClock.grievance_id == visible.c.id)
            .outerjoin(Category, Category.id == visible.c.category_id),
        )
        day = func.date(GrievanceStatusEvent.created_at)
        trends = counts(
            day,
            select(day, func.count())
            .where(
                GrievanceStatusEvent.grievance_id.in_(ids),
                GrievanceStatusEvent.new_status == "resolved",
            )
            .order_by(day),
        )
        breached = db.scalar(
            select(func.count(func.distinct(SlaAlert.grievance_id))).where(
                SlaAlert.grievance_id.in_(ids),
                SlaAlert.department_id == str(dep),
                SlaAlert.kind == "actual_breach",
                SlaAlert.active_slot == 1,
            )
        )
        latest = (
            select(SlaAdjustment.deadline)
            .where(SlaAdjustment.grievance_id == SlaClock.grievance_id)
            .order_by(SlaAdjustment.version.desc())
            .limit(1)
            .correlate(SlaClock)
            .scalar_subquery()
        )
        overdue = db.scalar(
            select(func.count())
            .select_from(visible)
            .join(SlaClock, SlaClock.grievance_id == visible.c.id)
            .where(
                visible.c.status.notin_(("resolved", "closed")),
                func.coalesce(latest, SlaClock.original_deadline) < datetime.now(UTC),
            )
        )
        groups = 0
        service = DuplicateService(sessions)
        for key in db.scalars(
            select(DuplicateGroup.id).where(
                DuplicateGroup.department_id == str(dep),
                DuplicateGroup.id.in_(
                    select(DuplicateMember.group_id).where(DuplicateMember.grievance_id.in_(ids))
                ),
            )
        ):
            try:
                roster = service.visible_group(db, actor.id, key)
                members = [str(m.grievance_id) for m in roster.members]
                if db.scalar(
                    select(func.count()).select_from(visible).where(visible.c.id.in_(members))
                ) == len(members):
                    groups += 1
            except DomainError as exc:
                if exc.status_code not in (403, 404, 409):
                    raise
        return dict(
            total=sum(status.values()),
            status=status,
            priority=priorities,
            resolutions=trends,
            active_breaches=breached,
            overdue=overdue,
            reviewed_groups=groups,
        )


@router.get("/departments/{dep}/cases/{gid}/tasks")
def case_tasks(dep: UUID, gid: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        if db.scalar(cases.visible(db, actor.id, str(dep)).where(Grievance.id == str(gid))) is None:
            raise cases.hidden()
        return [tasks.view(db, task) for task in db.scalars(
            select(DepartmentTask).where(DepartmentTask.grievance_id == str(gid))
            .order_by(DepartmentTask.deadline, DepartmentTask.id)
        )]


@router.get("/departments/{dep}/my-tasks")
def my_tasks(dep: UUID, actor: Actor, sessions: Sessions, limit: Limit = 25, offset: Offset = 0):
    with cases.transaction(sessions) as db:
        if not all(authorize(db, actor.id, code, department_id=str(dep)).allowed for code in (
            "grievance.update_department", "grievance.read_department",
        )):
            raise cases.hidden()
        rows = db.scalars(
            select(DepartmentTask)
            .join(Grievance, Grievance.id == DepartmentTask.grievance_id)
            .join(Category, Category.id == Grievance.category_id)
            .where(
                DepartmentTask.owner_id == actor.id, DepartmentTask.department_id == str(dep),
                Grievance.sensitive_snapshot.is_(False), Grievance.identity_hiding_snapshot.is_(False),
                Category.is_sensitive.is_(False), Category.is_identity_hiding.is_(False),
            )
            .order_by(DepartmentTask.deadline, DepartmentTask.id).limit(limit).offset(offset)
        )
        return [tasks.view(db, task) for task in rows]


@router.post("/cases/{gid}/tasks", status_code=201)
def create_task(gid: UUID, body: tasks.TaskCreate, actor: Actor, sessions: Sessions, request: Request):
    with cases.transaction(sessions, write=True) as db:
        return tasks.create(db, actor.id, str(gid), body, request.state.correlation_id)


@router.post("/tasks/{key}/decision")
def decide_task(key: UUID, body: tasks.TaskDecision, actor: Actor, sessions: Sessions, request: Request):
    with cases.transaction(sessions, write=True) as db:
        return tasks.step(db, actor.id, str(key), body, request.state.correlation_id)


@router.post("/tasks/{key}/handoff")
def handoff_task(key: UUID, body: tasks.TaskHandoff, actor: Actor, sessions: Sessions, request: Request):
    with cases.transaction(sessions, write=True) as db:
        return tasks.handoff(db, actor.id, str(key), body, request.state.correlation_id)


@router.get("/tasks/{key}/history")
def task_history(key: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        task = db.get(DepartmentTask, str(key))
        if task is None or task.owner_id != actor.id or not authorize(
            db, actor.id, "grievance.update_department", department_id=task.department_id,
        ).allowed:
            raise cases.hidden()
        cases.visible(db, actor.id, task.department_id)
        tasks.check_scope(db, task.grievance_id)
        return [
            dict(version=event.version, action=event.action, department=event.department_id,
                 requested_department=event.requested_department_id)
            for event in db.scalars(select(DepartmentTaskEvent)
                .where(DepartmentTaskEvent.task_id == task.id).order_by(DepartmentTaskEvent.version))
        ]


@router.get("/departments/{dep}/runs")
def runs(dep: UUID, actor: Actor, sessions: Sessions, engine: Engine):
    # Avoid taking the graph lock inside a database transaction.
    candidates = engine.owned_case_runs(actor.id, str(dep))
    with cases.transaction(sessions) as db:
        scope = cases.visible(db, actor.id, str(dep))
        references = {
            r.id: r.reference
            for r in db.scalars(
                scope.where(Grievance.id.in_([item["resource"] for item in candidates]))
            )
        }
        return [
            dict(**item, reference=references[item["resource"]])
            for item in candidates
            if item["resource"] in references
        ]
