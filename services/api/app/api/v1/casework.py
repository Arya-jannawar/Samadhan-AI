"""Officer lab API. Registered only by explicit local composition."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from sqlalchemy import exists, func, select
from sqlalchemy.orm import sessionmaker

from app.api.v1.auth import current_user
from app.api.v1.rag import primary_sessions
from app.api.v1.workflows import Engine
from app.core.errors import DomainError
from app.models import (
    AuditEvent,
    Category,
    Department,
    Grievance,
    GrievanceStatusEvent,
    ImportRun,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.models.casework import CaseDecision, IntakeReferral
from app.models.duplicates import DuplicatePair
from app.models.sla import SlaAdjustment, SlaAlert, SlaClock, SlaProposal
from app.schemas.grievance_draft import DraftView
from app.services import casework as cases
from app.services import catalog_advisory, routing_correction
from app.services import live_cases as live
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.officer_advisory import officer_advisory
from app.services.routine_receipt import eligible_category, prepare
from app.workflow.contracts import Event, Node


def private(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/casework", dependencies=[Depends(private)])
Actor = Annotated[User, Depends(current_user)]
Sessions = Annotated[sessionmaker, Depends(primary_sessions)]
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=10000)]


@router.post("/mine/{gid}/receipt-draft", response_model=DraftView)
def receipt_draft(gid: UUID, request: Request, actor: Actor, sessions: Sessions):
    if not getattr(request.app.state, "receipt_service", False):
        raise cases.hidden()
    with cases.transaction(sessions, write=True) as db:
        return DraftView.model_validate(prepare(db, actor.id, str(gid), request.state.correlation_id))


@router.post("/mine/{gid}/routing-draft/{destination}", response_model=DraftView)
def routing_draft(gid: UUID, destination: UUID, request: Request, actor: Actor, sessions: Sessions):
    if not getattr(request.app.state, "routing_service", False):
        raise cases.hidden()
    with cases.transaction(sessions, write=True) as db:
        return DraftView.model_validate(routing_correction.prepare(
            db, actor.id, str(gid), str(destination), request.state.correlation_id))


@router.get("/mine/drafts/{gid}/proposal-labels")
def proposal_labels(gid: UUID, actor: Actor, sessions: Sessions):
    from app.models import GrievanceDraft
    from app.services.grievance_draft import require_read

    with cases.transaction(sessions) as db:
        draft = db.get(GrievanceDraft, str(gid))
        if not draft:
            raise cases.hidden()
        require_read(db, actor.id, draft.owner_id)
        category = db.get(Category, draft.proposed_category_id) if draft.proposed_category_id else None
        department = db.get(Department, live.effective_department(db,category,draft.taluka)) if category else None
        return dict(version=draft.version, advisory=catalog_advisory.suggest(db, draft.complaint_text),
                    category_id=category.id if category else None,
                    category=(category.source_payload.get("subcategory") or category.name) if category else None,
                    department_id=department.id if department else None,
                    department=department.name if department else None)


@router.get("/access")
def access(actor: Actor, sessions: Sessions, limit: Limit = 50, offset: Offset = 0):
    with cases.transaction(sessions) as db:
        rows = db.execute(
            select(Department.id, Department.name)
            .join(UserRole, UserRole.department_id == Department.id)
            .where(UserRole.user_id == actor.id)
            .distinct()
            .order_by(Department.name, Department.id)
            .limit(limit)
            .offset(offset)
        )
        return dict(
            departments=[
                dict(
                    id=d,
                    name=n,
                    assign=authorize(
                        db, actor.id, "department.manage_assignments", department_id=d
                    ).allowed,
                )
                for d, n in rows
                if authorize(db, actor.id, "grievance.read_department", department_id=d).allowed
            ],
            admin=authorize(db, actor.id, "system.manage_configuration").allowed,
            audit=authorize(db, actor.id, "audit.read").allowed,
        )


def last_assignment():
    return (
        select(CaseDecision.assignee_id)
        .where(
            CaseDecision.grievance_id == Grievance.id,
            CaseDecision.department_id == Grievance.department_id,
            CaseDecision.action.in_(("route", "transfer", "assign")),
        )
        .order_by(CaseDecision.version.desc())
        .limit(1)
        .correlate(Grievance)
        .scalar_subquery()
    )


@router.get("/departments/{dep}/queue")
def queue(
    dep: UUID,
    actor: Actor,
    sessions: Sessions,
    limit: Limit = 20,
    offset: Offset = 0,
    reference: Annotated[str, Query(max_length=64)] = "",
    status: Annotated[str, Query(max_length=32)] = "",
    category: UUID | None = None,
    assignment: Literal["mine", "unassigned"] | None = None,
    submitted: date | None = None,
    review: bool | None = None,
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None,
    sla: Literal["actual_breach", "approaching_deadline", "elevated_risk"] | None = None,
):
    with cases.transaction(sessions) as db:
        q = cases.visible(db, actor.id, str(dep))
        if reference:
            q = q.where(Grievance.reference.startswith(reference, autoescape=True))
        if status:
            q = q.where(Grievance.status == status)
        if category:
            q = q.where(Grievance.category_id == str(category))
        if review is not None:
            q = q.where(Grievance.human_review_required == review)
        if priority:
            q = q.where(
                exists(
                    select(SlaClock.grievance_id).where(
                        SlaClock.grievance_id == Grievance.id,
                        SlaClock.policy["priority"].as_string() == priority,
                    )
                )
            )
        if submitted:
            q = q.where(func.date(Grievance.created_at) == submitted.isoformat())
        assigned=last_assignment()
        if db.info.get("live_policy"):
            assigned=func.coalesce(select(live.Work.assignee).where(live.Work.grievance==Grievance.id).correlate(Grievance).scalar_subquery(),assigned)
        if assignment:
            q = q.where(assigned == (actor.id if assignment == "mine" else None))
        if sla:
            q = q.where(
                exists(
                    select(SlaAlert.id).where(
                        SlaAlert.grievance_id == Grievance.id,
                        SlaAlert.department_id == str(dep),
                        SlaAlert.active_slot == 1,
                        SlaAlert.kind == sla,
                    )
                )
            )
        scope = q.subquery()
        counts = dict(
            db.execute(select(scope.c.status, func.count()).group_by(scope.c.status)).all()
        )
        ids = select(scope.c.id)
        counts["mine"] = db.scalar(
            select(func.count())
            .select_from(Grievance)
            .where(Grievance.id.in_(ids), assigned == actor.id)
        )
        counts["unassigned"] = db.scalar(
            select(func.count())
            .select_from(Grievance)
            .where(Grievance.id.in_(ids), assigned.is_(None))
        )
        counts.update(
            dict(
                db.execute(
                    select(SlaAlert.kind, func.count())
                    .where(
                        SlaAlert.grievance_id.in_(ids),
                        SlaAlert.department_id == str(dep),
                        SlaAlert.active_slot == 1,
                    )
                    .group_by(SlaAlert.kind)
                ).all()
            )
        )
        counts["pending_escalations"] = db.scalar(
            select(func.count())
            .select_from(SlaProposal)
            .where(
                SlaProposal.department_id == str(dep),
                SlaProposal.grievance_id.in_(ids),
                SlaProposal.state == "pending",
            )
        )
        counts["pending_pairs"] = db.scalar(
            select(func.count())
            .select_from(DuplicatePair)
            .where(
                DuplicatePair.department_id == str(dep),
                DuplicatePair.first_id.in_(ids),
                DuplicatePair.second_id.in_(ids),
                DuplicatePair.state == "pending",
            )
        )
        return dict(
            counts=counts,
            items=[
                cases.summary(row)
                for row in db.scalars(
                    q.order_by(Grievance.created_at, Grievance.id).limit(limit).offset(offset)
                )
            ],
        )


@router.get("/departments/{dep}/cases/{gid}")
def detail(
    request: Request, dep: UUID, gid: UUID, actor: Actor, sessions: Sessions, limit: Limit = 25, offset: Offset = 0
):
    with cases.transaction(sessions, write=True) as db:
        row = db.scalar(cases.visible(db, actor.id, str(dep)).where(Grievance.id == str(gid)))
        if row is None:
            raise cases.hidden()
        cat = db.get(Category, row.category_id) if row.category_id else None
        work=live.current(db,row.id)
        show_text = (
            not (work and work.rule["protected"])
            and (not work or row.sensitive_snapshot is False)
            and cat is not None
            and cat.is_identity_hiding is False
            and row.identity_hiding_snapshot is False
        )
        referral = db.get(IntakeReferral, row.id)
        referred = db.get(Category, referral.category_id) if referral and referral.department_id == str(dep) else None
        assignment = cases.latest(db, row.id, "assign")
        advisory = officer_advisory(row, cat)
        if advisory["state"] == "advisory":
            score = advisory["confidence"]
            append_audit(db, AuditInput("SYSTEM", None, "advisory.infer", "grievance", row.id,
                "advisory", "tone_abstained" if score is None else "tone_scored",
                request.state.correlation_id, advisory["model"], score))
        decisions = cases.history(db, row.id, limit=limit, offset=offset)
        if not show_text:
            for item in decisions:
                item["note"] = None
        return dict(
            **cases.summary(row),
            live=work.view() if work else None,
            answers=work.answers if work and show_text else {},
            policy=cases.policy_gate(row, cat),
            citizen_service=(referred.source_payload.get('subcategory') or referred.name) if referred else None,
            advisory=advisory,
            statement=row.complaint_text if show_text else None,
            locality=row.locality if show_text else None,
            taluka=row.taluka if show_text else None,
            assignee=work.assignee if work and work.assignee else assignment.assignee_id
            if assignment and assignment.department_id == str(dep)
            else None,
            history=decisions,
            pending_escalations=list(
                db.scalars(
                    select(SlaProposal.id)
                    .where(
                        SlaProposal.grievance_id == row.id,
                        SlaProposal.department_id == str(dep),
                        SlaProposal.state == "pending",
                    )
                    .order_by(SlaProposal.id)
                    .limit(limit)
                    .offset(offset)
                )
            ),
            events=[
                dict(status=e.new_status, at=e.created_at)
                for e in db.scalars(
                    select(GrievanceStatusEvent)
                    .where(GrievanceStatusEvent.grievance_id == row.id)
                    .order_by(GrievanceStatusEvent.created_at.desc(), GrievanceStatusEvent.id)
                    .limit(limit)
                    .offset(offset)
                )
            ],
        )


@router.get("/departments/{dep}/options")
def options(dep: UUID, actor: Actor, sessions: Sessions, limit: Limit = 50, offset: Offset = 0):
    with cases.transaction(sessions) as db:
        cases.visible(db, actor.id, str(dep))
        snapshot=live.active(db)
        eligible=Category.responsible_department_id == str(dep)
        if snapshot:
            code=db.get(Department,str(dep)).external_id
            codes=[key for key,c in snapshot.policy["categories"].items() if c["responsible_department_id"]==code or any(local["department_id"]==code for local in snapshot.policy["local"].get(key,{}).values())]
            eligible=eligible | Category.external_id.in_(codes)
        categories = db.scalars(
            select(Category)
            .where(eligible)
            .order_by(Category.name, Category.id)
            .limit(limit)
            .offset(offset)
        )
        staff = db.scalars(
            select(User)
            .join(UserRole)
            .where(UserRole.department_id == str(dep), User.is_active.is_(True))
            .distinct()
            .order_by(User.display_name, User.id)
            .limit(limit)
            .offset(offset)
        )
        return dict(
            transfers=[
                dict(id=c.id, name=f"{department.name} / {c.source_payload.get('subcategory') or c.name}")
                for c, department in db.execute(select(Category, Department)
                    .join(Department, Category.responsible_department_id == Department.id)
                    .where(Department.id != str(dep), Department.id.in_(select(UserRole.department_id)
                        .where(UserRole.user_id == actor.id))).order_by(Department.name, Category.name)
                    .limit(limit).offset(offset))
                if authorize(db, actor.id, "department.manage_assignments", department_id=department.id).allowed
            ],
            categories=[dict(id=c.id, name=c.source_payload.get("subcategory") or c.name) for c in categories],
            officers=[
                dict(id=u.id, name=u.display_name)
                for u in staff
                if authorize(
                    db, u.id, "grievance.update_department", department_id=str(dep)
                ).allowed
            ],
        )


@router.post("/departments/{dep}/cases/{gid}/decisions")
def decide(
    dep: UUID, gid: UUID, body: cases.Command, actor: Actor, sessions: Sessions, request: Request,
    background_tasks: BackgroundTasks,
):
    from app.services.agent_autopilot import agent_autopilot_enabled, start_autopilot_pipeline

    result = cases.change(
        sessions, actor.id, str(gid), str(dep), body, request.state.correlation_id,
        routing_service=getattr(request.app.state, "routing_service", False),
    )
    if body.action == "route" and agent_autopilot_enabled():
        background_tasks.add_task(
            start_autopilot_pipeline, str(gid), request.state.correlation_id,
            sessions=sessions, expected_version=result["version"],
        )
    return result


@router.get("/mine/{gid}/resolutions")
def resolutions(gid: UUID, actor: Actor, sessions: Sessions, request: Request, limit: Limit = 25, offset: Offset = 0):
    with cases.transaction(sessions) as db:
        row = cases.citizen_case(db, actor.id, str(gid))
        department = db.get(Department, row.department_id) if row.department_id else None
        from app.services.review_source import APPROVED_HASHES

        cat = db.get(Category, row.category_id) if row.category_id else None
        target_days = None
        if cat and department and cat.responsible_department_id == department.id:
            fields = cat.source_payload
            days = fields.get("sla_days")
            if (fields.get("category_id") == cat.external_id and fields.get("responsible_department_id") == department.external_id
                    and isinstance(days, str) and days.isascii() and days.isdigit() and 1 <= int(days) <= 3650
                    and db.scalar(select(ImportRun.id).where(ImportRun.dataset_name == "grievance_category_master",
                          ImportRun.checksum == APPROVED_HASHES["grievance_category_master"], ImportRun.status == "completed").limit(1))):
                target_days = int(days)
        work=live.current(db,row.id)
        clock = db.get(SlaClock, row.id)
        adjusted = db.scalar(select(SlaAdjustment.deadline).where(SlaAdjustment.grievance_id == row.id)
                             .order_by(SlaAdjustment.version.desc()).limit(1)) if clock else None
        return dict(
            department=work.rule["name"] if work else (
                f"{department.external_id} · {department.name}" if department else None
            ),
            progress=[dict(action=a, at=t) for a, t in db.execute(
                select(CaseDecision.action, CaseDecision.created_at).where(CaseDecision.grievance_id == row.id)
                .order_by(CaseDecision.version.desc()).limit(limit).offset(offset))],
            live=work.view() if work else None,
            service_target_days=work.rule["days"] if work else target_days,
            deadline=work.deadline if work else adjusted or (clock.original_deadline if clock else None),
            status=row.status,
            version=row.version,
            routing_targets=[dict(id=d.id, name=d.name) for d in routing_correction.targets(db, actor.id, row)]
                if getattr(request.app.state, "routing_service", False) else [],
            receipt_available=bool(getattr(request.app.state, "receipt_service", False)
                                   and eligible_category(db, actor.id, row)),
            history=cases.history(db, row.id, True, limit, offset),
        )


@router.post("/mine/{gid}/decisions")
def citizen_decision(
    gid: UUID, body: cases.Command, actor: Actor, sessions: Sessions, request: Request
):
    return cases.change(sessions, actor.id, str(gid), None, body, request.state.correlation_id)


@router.get("/admin/{section}")
def admin(
    section: Literal["departments", "categories", "users", "grants", "assignments", "audit"],
    actor: Actor,
    sessions: Sessions,
    limit: Limit = 20,
    offset: Offset = 0,
    correlation: UUID | None = None,
):
    with cases.transaction(sessions) as db:
        perm = "audit.read" if section == "audit" else "system.manage_configuration"
        if not authorize(db, actor.id, perm).allowed:
            raise DomainError("forbidden", "Access denied", 403)
        queries = {
            "departments": select(Department.id, Department.external_id.label("code"), Department.name).order_by(
                Department.name, Department.id
            ),
            "categories": select(
                Category.external_id.label("code"), Category.name,
                Category.source_payload["subcategory"].as_string().label("subcategory"),
                Department.external_id.label("department"), Category.is_sensitive, Category.is_identity_hiding
            ).join(Department, Department.id == Category.responsible_department_id).order_by(Category.external_id),
            "users": select(User.id, User.is_active).order_by(User.id),
            "assignments": select(UserRole.user_id, Role.code, Department.name.label("department"))
            .join(Role, Role.id == UserRole.role_id)
            .outerjoin(Department, Department.id == UserRole.department_id)
            .order_by(Department.name, Role.code, UserRole.id),
            "grants": select(Role.code, Permission.code.label("permission"))
            .join(RolePermission, RolePermission.role_id == Role.id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .order_by(Role.code, Permission.code),
            "audit": select(
                AuditEvent.created_at,
                AuditEvent.correlation_id,
                AuditEvent.action,
                AuditEvent.outcome,
                AuditEvent.reason_code,
            )
            .where(AuditEvent.action.in_(["case." + action for action in cases.REASONS]))
            .order_by(AuditEvent.created_at.desc(), AuditEvent.id),
        }
        q = queries[section]
        if section == "audit" and correlation:
            q = q.where(AuditEvent.correlation_id == str(correlation))
        return db.execute(q.limit(limit).offset(offset)).mappings().all()


@router.get("/runs/{run}/events", response_model=list[Event])
def workflow_events(
    run: UUID,
    actor: Actor,
    engine: Engine,
    limit: Limit = 10,
    offset: Offset = 0,
    node: Node | None = None,
):
    # The runtime checks current actor/resource authority and bounds each run's event buffer.
    events = engine.events(actor.id, run)
    return [event for event in events if node is None or event.node == node][
        offset : offset + limit
    ]


@router.get("/departments/{dep}/cases/{gid}/trace", response_model=list[Event])
def case_trace(
    dep: UUID,
    gid: UUID,
    actor: Actor,
    sessions: Sessions,
    engine: Engine,
    correlation: UUID | None = None,
):
    def require_visibility():
        with cases.transaction(sessions) as db:
            if not authorize(db, actor.id, "audit.read").allowed:
                raise DomainError("forbidden", "Audit permission required", 403)
            query = cases.visible(db, actor.id, str(dep)).where(Grievance.id == str(gid))
            if db.scalar(query) is None:
                raise cases.hidden()

    require_visibility()
    # A busy graph can hold its lock across a SQL write. Release the read transaction
    # before selecting events and validate a nonempty snapshot again before disclosure.
    events = engine.case_events(gid, dep, correlation)
    if events:
        require_visibility()
    return events
