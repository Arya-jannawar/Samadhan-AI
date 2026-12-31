"""Officer lab API. Registered only by explicit local composition."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import exists, func, select
from sqlalchemy.orm import sessionmaker

from app.api.v1 import rag as rag_api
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
from app.models.casework import CaseDecision, CaseMandate, IntakeReferral
from app.models.department_task import DepartmentTask, DepartmentTaskEvent
from app.models.duplicates import DuplicatePair
from app.models.sla import SlaAdjustment, SlaAlert, SlaClock, SlaProposal
from app.rag.finalization import Decision, finalize
from app.schemas.grievance_draft import DraftView
from app.services import casework as cases
from app.services import catalog_advisory, routing_correction
from app.services import department_tasks as tasks
from app.services import live_cases as live
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.grievance_registration import owned as owned_grievance
from app.services.officer_advisory import officer_advisory
from app.services.privacy import load_category_policy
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


EXCLUDED_PORTAL_DEPARTMENTS = frozenset(
    {"D006", "D007", "D009", "D014", "D015", "D017", "D018", "D020"}
)
PORTAL_DEPARTMENT_LABELS = {
    "D001": "Roads and Infrastructure",
    "D002": "Water Supply",
    "D003": "Sanitation",
    "D004": "Public Health",
    "D005": "Electricity",
    "D008": "Government Services",
    "D010": "Social Welfare",
    "D011": "Education",
    "D012": "Public Transport",
    "D013": "Agriculture",
    "D016": "Public Safety",
    "D019": "Disaster Management",
}


def _portal_dept_name(external_id: str | None, fallback: str) -> str:
    return PORTAL_DEPARTMENT_LABELS.get(external_id or "", fallback)


@router.get("/access")
def access(actor: Actor, sessions: Sessions, limit: Limit = 50, offset: Offset = 0):
    with cases.transaction(sessions) as db:
        is_admin = authorize(db, actor.id, "system.manage_configuration").allowed
        if is_admin:
            rows = db.execute(
                select(Department.id, Department.external_id, Department.name)
                .where(Department.external_id.notin_(EXCLUDED_PORTAL_DEPARTMENTS))
                .order_by(Department.name, Department.id)
                .limit(limit)
                .offset(offset)
            )
            depts = [
                dict(
                    id=d,
                    name=_portal_dept_name(ext, n),
                    assign=authorize(
                        db, actor.id, "department.manage_assignments", department_id=d
                    ).allowed,
                )
                for d, ext, n in rows
                if authorize(db, actor.id, "grievance.read_department", department_id=d).allowed
            ]
        else:
            rows = db.execute(
                select(Department.id, Department.external_id, Department.name)
                .join(UserRole, UserRole.department_id == Department.id)
                .where(UserRole.user_id == actor.id)
                .distinct()
                .order_by(Department.name, Department.id)
                .limit(limit)
                .offset(offset)
            )
            depts = [
                dict(
                    id=d,
                    name=_portal_dept_name(ext, n),
                    assign=authorize(
                        db, actor.id, "department.manage_assignments", department_id=d
                    ).allowed,
                )
                for d, ext, n in rows
                if authorize(db, actor.id, "grievance.read_department", department_id=d).allowed
            ]
        # Order departments with visible cases first so Overview lands on an active queue
        active_counts = dict(
            db.execute(
                select(Grievance.department_id, func.count())
                .where(Grievance.department_id.in_([d["id"] for d in depts]))
                .group_by(Grievance.department_id)
            ).all()
        ) if depts else {}
        depts.sort(key=lambda d: (-active_counts.get(d["id"], 0), d["name"]))
        role_scope = (
            "admin"
            if is_admin
            else ("supervisor" if any(d["assign"] for d in depts) else "officer")
        )
        return dict(
            departments=depts,
            role_scope=role_scope,
            admin=is_admin,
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


@router.get("/grievances")
def all_grievances(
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
    from sqlalchemy import or_

    with cases.transaction(sessions) as db:
        is_admin = authorize(db, actor.id, "system.manage_configuration").allowed
        has_audit = authorize(db, actor.id, "audit.read").allowed
        if is_admin:
            dept_rows = list(
                db.scalars(
                    select(Department)
                    .where(Department.external_id.notin_(EXCLUDED_PORTAL_DEPARTMENTS))
                    .order_by(Department.name)
                )
            )
        else:
            dept_rows = list(
                db.scalars(
                    select(Department)
                    .join(UserRole, UserRole.department_id == Department.id)
                    .where(UserRole.user_id == actor.id)
                    .distinct()
                    .order_by(Department.name)
                )
            )
        auth_depts = [
            d
            for d in dept_rows
            if authorize(db, actor.id, "grievance.read_department", department_id=d.id).allowed
        ]
        dept_names = {d.id: _portal_dept_name(d.external_id, d.name) for d in auth_depts}
        auth_dep_ids = [d.id for d in auth_depts]

        initial_review_count = (
            db.scalar(
                select(func.count())
                .select_from(Grievance)
                .where(
                    Grievance.status == "awaiting_human_review",
                    Grievance.department_id.is_(None),
                )
            )
            if (is_admin and has_audit)
            else None
        )

        if not auth_dep_ids:
            return dict(
                total=0,
                counts={},
                initial_review_count=initial_review_count,
                categories=[],
                items=[],
            )

        # Build union of per-department visible IDs using cases.visible() to preserve RBAC & privacy
        per_dep_filters = []
        for dep_id in auth_dep_ids:
            dep_visible = cases.visible(db, actor.id, dep_id).with_only_columns(Grievance.id)
            per_dep_filters.append(Grievance.id.in_(dep_visible))

        q = select(Grievance).where(or_(*per_dep_filters))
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
        assigned = last_assignment()
        if db.info.get("live_policy"):
            assigned = func.coalesce(
                select(live.Work.assignee)
                .where(live.Work.grievance == Grievance.id)
                .correlate(Grievance)
                .scalar_subquery(),
                assigned,
            )
        if assignment:
            q = q.where(assigned == (actor.id if assignment == "mine" else None))
        if sla:
            q = q.where(
                exists(
                    select(SlaAlert.id).where(
                        SlaAlert.grievance_id == Grievance.id,
                        SlaAlert.department_id.in_(auth_dep_ids),
                        SlaAlert.active_slot == 1,
                        SlaAlert.kind == sla,
                    )
                )
            )

        scope = q.subquery()
        total = db.scalar(select(func.count()).select_from(scope)) or 0
        counts = dict(
            db.execute(select(scope.c.status, func.count()).group_by(scope.c.status)).all()
        )
        ids = select(scope.c.id)
        counts["mine"] = (
            db.scalar(
                select(func.count())
                .select_from(Grievance)
                .where(Grievance.id.in_(ids), assigned == actor.id)
            )
            or 0
        )
        counts["unassigned"] = (
            db.scalar(
                select(func.count())
                .select_from(Grievance)
                .where(Grievance.id.in_(ids), assigned.is_(None))
            )
            or 0
        )
        counts.update(
            dict(
                db.execute(
                    select(SlaAlert.kind, func.count())
                    .where(
                        SlaAlert.grievance_id.in_(ids),
                        SlaAlert.department_id.in_(auth_dep_ids),
                        SlaAlert.active_slot == 1,
                    )
                    .group_by(SlaAlert.kind)
                ).all()
            )
        )
        cat_rows = db.execute(
            select(Category.id, Category.name)
            .where(Category.responsible_department_id.in_(auth_dep_ids))
            .order_by(Category.name)
        ).all()
        items = []
        for row in db.scalars(
            q.order_by(Grievance.created_at.desc(), Grievance.id.desc()).limit(limit).offset(offset)
        ):
            item = cases.summary(row, db)
            item["department_name"] = dept_names.get(row.department_id, "")
            items.append(item)
        return dict(
            total=total,
            counts=counts,
            initial_review_count=initial_review_count,
            categories=[dict(id=cid, name=cname) for cid, cname in cat_rows],
            items=items,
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
                cases.summary(row, db)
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
        cat_policy = load_category_policy(db, cat.id)[0] if cat is not None else None
        eligible_for_rag = (
            show_text
            and row.sensitive_snapshot is False
            and row.identity_hiding_snapshot is False
            and row.human_review_required is False
            and cat is not None
            and not cat.is_sensitive
            and not cat.is_identity_hiding
            and cat_policy is not None
            and cat_policy.external_processing_allowed
            and not cat_policy.human_review_required
        )
        payload = dict(
            **cases.summary(row, db),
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
            reassignment_history=[d for d in decisions if d.get("action") == "transfer"],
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

    if not eligible_for_rag:
        payload["rag_evidence"] = {
            "status": "withheld",
            "supporting_ids": [],
            "summary": "Withheld by category or privacy policy",
            "human_review_required": True,
        }
        return payload

    try:
        rag_res = finalize(
            sessions,
            rag_api.recommendation_services(),
            Decision(uuid4(), UUID(actor.id), gid, UUID(request.state.correlation_id)),
            3,
            require_authorization_audit=True,
        )
        payload["rag_evidence"] = {
            "status": rag_res.status,
            "supporting_ids": [str(item) for item in rag_res.supporting_ids],
            "evidence_summary": rag_res.evidence_summary,
            "suggestion": rag_res.suggestion,
            "provenance": rag_res.provenance,
            "human_review_required": rag_res.human_review_required,
            "error": rag_res.error,
        }
    except DomainError:
        payload["rag_evidence"] = {
            "status": "unavailable",
            "supporting_ids": [],
            "summary": "No approved RAG index ready",
            "error": "unavailable",
            "human_review_required": True,
        }
    return payload


def _officer_priority_meta(user: User) -> tuple[str, str]:
    email = (user.email or "").lower()
    name = (user.display_name or "").lower()
    if "supervisor" in email or "supervisor" in name:
        return "high", "Supervisor · High / Urgent"
    if "admin" in email or "administrator" in name:
        return "low", "Admin · Low / Routine"
    return "low", "Duty Officer · Low / Normal"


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
                dict(
                    id=c.id,
                    name=f"{_portal_dept_name(department.external_id, department.name)} / {c.source_payload.get('subcategory') or c.name}",
                )
                for c, department in db.execute(
                    select(Category, Department)
                    .join(Department, Category.responsible_department_id == Department.id)
                    .where(
                        Department.id != str(dep),
                        Department.external_id.notin_(EXCLUDED_PORTAL_DEPARTMENTS),
                        Department.id.in_(
                            select(UserRole.department_id).where(UserRole.user_id == actor.id)
                        ),
                    )
                    .order_by(Department.name, Category.name)
                    .limit(limit)
                    .offset(offset)
                )
                if authorize(
                    db, actor.id, "department.manage_assignments", department_id=department.id
                ).allowed
            ],
            categories=[dict(id=c.id, name=c.source_payload.get("subcategory") or c.name) for c in categories],
            officers=[
                {
                    "id": u.id,
                    "name": u.display_name,
                    "priority_tier": _officer_priority_meta(u)[0],
                    "role_label": _officer_priority_meta(u)[1],
                }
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


class ReferralInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)
    category: UUID
    consent: Literal[True]


@router.get("/mine/{gid}/referral")
def get_referral(gid: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        row = owned_grievance(db, actor.id, str(gid))
        existing = db.get(IntakeReferral, row.id)
        if existing is not None:
            return {"selected": existing.category_id, "options": []}
        if row.status != "awaiting_human_review":
            return {"selected": None, "options": []}
        cats = list(
            db.scalars(
                select(Category)
                .where(
                    Category.responsible_department_id.is_not(None),
                    Category.is_sensitive.is_(False),
                    Category.is_identity_hiding.is_(False),
                )
                .order_by(Category.name, Category.id)
                .limit(100)
            )
        )
        return {
            "selected": None,
            "options": [
                {
                    "id": c.id,
                    "label": (
                        (c.source_payload or {}).get("subcategory") or c.name
                        if isinstance(c.source_payload, dict)
                        else c.name
                    ),
                }
                for c in cats
            ],
        }


@router.post("/mine/{gid}/referral")
def submit_referral(
    gid: UUID, body: ReferralInput, actor: Actor, sessions: Sessions, request: Request
):
    with cases.transaction(sessions, write=True) as db:
        row = owned_grievance(db, actor.id, str(gid))
        if row.version != body.version or row.status != "awaiting_human_review":
            raise DomainError("draft_conflict", "Grievance state or version conflict", 409)
        if db.get(IntakeReferral, row.id) is not None:
            raise DomainError("referral_exists", "Service referral already recorded", 409)
        cat = db.get(Category, str(body.category))
        if cat is None or not cat.responsible_department_id:
            raise DomainError("invalid_category", "Selected service is unavailable", 404)
        if cat.is_sensitive or cat.is_identity_hiding:
            raise DomainError("forbidden", "Selected service requires protected intake", 403)
        dep_id = live.effective_department(db, cat, row.taluka) or cat.responsible_department_id
        audit_row = append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor.id,
                "grievance.refer",
                "grievance",
                row.id,
                "succeeded",
                "referral_recorded",
                request.state.correlation_id,
            ),
        )
        db.flush()
        db.add(
            IntakeReferral(
                grievance_id=row.id,
                category_id=cat.id,
                department_id=dep_id,
                audit_id=audit_row.id,
            )
        )
        return {"recorded": True}


class DelegateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    department: UUID
    officer: UUID
    version: int = Field(ge=1)
    protected_review: Literal[True]


@router.get("/intake")
def list_intake(
    actor: Actor,
    sessions: Sessions,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    with cases.transaction(sessions) as db:
        if not (
            authorize(db, actor.id, "system.manage_configuration").allowed
            and authorize(db, actor.id, "audit.read").allowed
        ):
            raise DomainError("forbidden", "Administrator intake access required", 403)
        rows = list(
            db.scalars(
                select(Grievance)
                .where(
                    Grievance.status == "awaiting_human_review",
                    Grievance.department_id.is_(None),
                )
                .order_by(Grievance.created_at.desc(), Grievance.id.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        out = []
        for row in rows:
            ref = db.get(IntakeReferral, row.id)
            req_dep = db.get(Department, ref.department_id).name if ref else None
            mandate_actor_id = db.scalar(
                select(CaseMandate.actor_id).where(CaseMandate.grievance_id == row.id).limit(1)
            )
            delegated = mandate_actor_id is not None
            mandate_user = db.get(User, mandate_actor_id) if mandate_actor_id else None
            out.append(
                {
                    "id": row.id,
                    "reference": row.reference,
                    "version": row.version,
                    "submitted": row.created_at.isoformat() if row.created_at else "",
                    "requested_department": req_dep,
                    "delegated": delegated,
                    "designated_reviewer": mandate_user.display_name if mandate_user else None,
                    "review_state": "Reviewer designated" if delegated else "Awaiting initial routing",
                }
            )
        return out


@router.get("/intake-reviewers")
def list_intake_reviewers(actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        if not (
            authorize(db, actor.id, "system.manage_configuration").allowed
            and authorize(db, actor.id, "audit.read").allowed
        ):
            raise DomainError("forbidden", "Administrator intake access required", 403)
        rows = db.execute(
            select(User.id, User.display_name, User.email, Department.id, Department.name)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .join(Department, Department.id == UserRole.department_id)
            .where(Role.code.in_(("officer", "department_admin")), User.is_active.is_(True))
            .distinct()
            .order_by(Department.name, User.display_name)
        ).all()
        return [
            {
                "officer": uid,
                "department": did,
                "label": f"{dname} · {uname or uemail}",
            }
            for uid, uname, uemail, did, dname in rows
        ]


@router.post("/intake/{gid}/delegate")
def delegate_intake(
    gid: UUID, body: DelegateInput, actor: Actor, sessions: Sessions, request: Request
):
    with cases.transaction(sessions, write=True) as db:
        if not (
            authorize(db, actor.id, "system.manage_configuration").allowed
            and authorize(db, actor.id, "audit.read").allowed
        ):
            raise DomainError("forbidden", "Administrator intake access required", 403)
        row = db.get(Grievance, str(gid))
        if row is None:
            raise cases.hidden()
        if row.version != body.version or row.status != "awaiting_human_review":
            raise cases.conflict()
        dep = db.get(Department, str(body.department))
        if dep is None:
            raise DomainError("invalid_department", "Department not found", 404)
        valid_reviewer = db.scalar(
            select(UserRole.user_id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                UserRole.user_id == str(body.officer),
                UserRole.department_id == dep.id,
                Role.code.in_(("officer", "department_admin")),
            )
            .limit(1)
        )
        if valid_reviewer is None:
            raise DomainError("invalid_reviewer", "Officer is not assigned to this department", 400)
        for perm in (
            "case.review_initial",
            "case.handle_sensitive",
            "case.handle_identity_hidden",
        ):
            if db.get(CaseMandate, (str(body.officer), row.id, dep.id, perm)) is None:
                db.add(
                    CaseMandate(
                        actor_id=str(body.officer),
                        grievance_id=row.id,
                        department_id=dep.id,
                        permission=perm,
                    )
                )
        row.department_id = dep.id
        row.status = "routed"
        row.version += 1
        db.add(
            GrievanceStatusEvent(
                grievance_id=row.id,
                previous_status="awaiting_human_review",
                new_status="routed",
                actor_id=actor.id,
                actor_type="HUMAN",
                correlation_id=request.state.correlation_id,
                reason_code="routed",
                created_at=datetime.now(UTC),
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


class IntakeDecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["route", "clarify", "reject"]
    version: int = Field(ge=1)
    category: UUID | None = None
    reason: str = Field(min_length=1, max_length=2000)


def _authorize_intake_viewer(db, actor_id: str, gid: str) -> tuple[bool, bool]:
    is_admin = (
        authorize(db, actor_id, "system.manage_configuration").allowed
        and authorize(db, actor_id, "audit.read").allowed
    )
    is_designated = (
        db.scalar(
            select(CaseMandate.actor_id)
            .where(CaseMandate.grievance_id == gid, CaseMandate.actor_id == actor_id)
            .limit(1)
        )
        is not None
    )
    if not (is_admin or is_designated):
        raise DomainError("forbidden", "Authorized intake reviewer access required", 403)
    return is_admin, is_designated


@router.get("/intake/{gid}")
def get_intake_detail(gid: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        row = db.get(Grievance, str(gid))
        if row is None:
            raise cases.hidden()
        _, is_designated = _authorize_intake_viewer(db, actor.id, row.id)

        ref = db.get(IntakeReferral, row.id)
        req_cat = db.get(Category, ref.category_id) if ref and ref.category_id else None
        req_dep = db.get(Department, ref.department_id) if ref and ref.department_id else None
        cur_cat = db.get(Category, row.category_id) if row.category_id else None
        cur_dep = db.get(Department, row.department_id) if row.department_id else None
        mandate_actor_id = db.scalar(
            select(CaseMandate.actor_id).where(CaseMandate.grievance_id == row.id).limit(1)
        )
        mandate_user = db.get(User, mandate_actor_id) if mandate_actor_id else None

        is_protected = bool(
            row.sensitive_snapshot is True
            or row.identity_hiding_snapshot is True
            or row.owner_id == "anonymous-vault"
        )
        can_unseal = is_designated or not is_protected
        sealed = not can_unseal

        categories = [
            {
                "id": c.id,
                "name": f"{_portal_dept_name(d.external_id, d.name)} / {c.source_payload.get('subcategory') or c.name}",
                "department_id": d.id,
                "department_name": _portal_dept_name(d.external_id, d.name),
            }
            for c, d in db.execute(
                select(Category, Department)
                .join(Department, Category.responsible_department_id == Department.id)
                .where(Department.external_id.notin_(EXCLUDED_PORTAL_DEPARTMENTS))
                .order_by(Department.name, Category.name)
            )
        ]

        return {
            "id": row.id,
            "reference": row.reference,
            "status": row.status,
            "version": row.version,
            "submitted": row.created_at.isoformat() if row.created_at else "",
            "awaiting_initial_routing": row.status == "awaiting_human_review" and row.department_id is None,
            "priority": cases.compute_case_priority(db, row, cur_cat or req_cat),
            "suggested_category": (req_cat.source_payload.get("subcategory") or req_cat.name) if req_cat else (
                (cur_cat.source_payload.get("subcategory") or cur_cat.name) if cur_cat else None
            ),
            "suggested_department": _portal_dept_name(req_dep.external_id, req_dep.name) if req_dep else (
                _portal_dept_name(cur_dep.external_id, cur_dep.name) if cur_dep else None
            ),
            "delegated": mandate_actor_id is not None,
            "designated_reviewer": mandate_user.display_name if mandate_user else None,
            "review_state": "Reviewer designated" if mandate_actor_id else (
                "Awaiting initial routing" if row.department_id is None else "Routed"
            ),
            "protected": is_protected,
            "sealed": sealed,
            "complaint_text": row.complaint_text if can_unseal else None,
            "citizen_identity_sealed": True,
            "locality": row.locality if can_unseal else None,
            "taluka": row.taluka if can_unseal else None,
            "categories": categories,
        }


@router.post("/intake/{gid}/decision")
def decide_intake(
    gid: UUID, body: IntakeDecisionInput, actor: Actor, sessions: Sessions, request: Request
):
    with cases.transaction(sessions, write=True) as db:
        is_admin, is_designated = _authorize_intake_viewer(db, actor.id, str(gid))
        if not is_admin and not is_designated:
            raise DomainError("forbidden", "Authorized intake reviewer access required", 403)
        row = db.get(Grievance, str(gid))
        if row is None:
            raise cases.hidden()
        if row.version != body.version or row.status != "awaiting_human_review":
            raise cases.conflict()

        if body.action == "route":
            if body.category is None:
                raise DomainError("category_required", "Select a category to route", 422)
            cat = db.get(Category, str(body.category))
            if cat is None or db.get(Department, cat.responsible_department_id) is None:
                raise DomainError("invalid_category", "Category not found", 404)
            target_dep = live.effective_department(db, cat, row.taluka)
            if row.sensitive_snapshot is None:
                row.sensitive_snapshot = cat.is_sensitive
            if row.identity_hiding_snapshot is None:
                row.identity_hiding_snapshot = cat.is_identity_hiding
            row.category_id = cat.id
            row.department_id = target_dep
            row.status = "routed"
            row.human_review_required = not (
                row.sensitive_snapshot is False
                and row.identity_hiding_snapshot is False
                and cat.is_sensitive is False
                and cat.is_identity_hiding is False
            )
            row.version += 1
            audit = append_audit(
                db,
                AuditInput(
                    "HUMAN",
                    actor.id,
                    "case.route",
                    "grievance",
                    row.id,
                    "succeeded",
                    "review_completed",
                    request.state.correlation_id,
                ),
            )
            db.add(
                CaseDecision(
                    grievance_id=row.id,
                    version=row.version,
                    action="route",
                    created_at=datetime.now(UTC),
                    category_id=row.category_id,
                    department_id=row.department_id,
                    audit_id=audit.id,
                    note=body.reason,
                )
            )
            db.add(
                GrievanceStatusEvent(
                    grievance_id=row.id,
                    previous_status="awaiting_human_review",
                    new_status="routed",
                    actor_id=actor.id,
                    actor_type="HUMAN",
                    correlation_id=request.state.correlation_id,
                    reason_code="routed",
                    created_at=datetime.now(UTC),
                )
            )
            dep_row = db.get(Department, target_dep)
            return {
                "status": row.status,
                "version": row.version,
                "department_id": target_dep,
                "department_name": _portal_dept_name(dep_row.external_id, dep_row.name) if dep_row else None,
            }

        if body.action == "clarify":
            row.version += 1
            append_audit(
                db,
                AuditInput(
                    "HUMAN",
                    actor.id,
                    "case.clarification_requested",
                    "grievance",
                    row.id,
                    "succeeded",
                    "clarification_requested",
                    request.state.correlation_id,
                ),
            )
            return {"status": row.status, "version": row.version}

        # reject invalid report
        row.status = "closed"
        row.human_review_required = False
        row.version += 1
        append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor.id,
                "case.rejected_invalid",
                "grievance",
                row.id,
                "succeeded",
                "invalid_report_rejected",
                request.state.correlation_id,
            ),
        )
        db.add(
            GrievanceStatusEvent(
                grievance_id=row.id,
                previous_status="awaiting_human_review",
                new_status="closed",
                actor_id=actor.id,
                actor_type="HUMAN",
                correlation_id=request.state.correlation_id,
                reason_code="invalid_report_rejected",
                created_at=datetime.now(UTC),
            )
        )
        return {"status": row.status, "version": row.version}


@router.get("/departments/{dep}/analytics")
def department_analytics(dep: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        rows = list(db.scalars(cases.visible(db, actor.id, str(dep))))
        status_counts: dict[str, int] = {}
        priority_counts: dict[str, int] = {}
        resolutions: dict[str, int] = {}
        now = datetime.now(UTC)
        overdue = 0
        ids = [r.id for r in rows]
        for r in rows:
            status_counts[r.status] = status_counts.get(r.status, 0) + 1
            prio = cases.compute_case_priority(db, r)
            priority_counts[prio] = priority_counts.get(prio, 0) + 1
            if r.status not in ("resolved", "closed"):
                clock = db.get(SlaClock, r.id)
                if clock and clock.original_deadline and clock.original_deadline < now:
                    overdue += 1
        if ids:
            for dt in db.scalars(
                select(CaseDecision.created_at).where(
                    CaseDecision.grievance_id.in_(ids),
                    CaseDecision.action == "resolve",
                )
            ):
                day = dt.date().isoformat() if dt else ""
                if day:
                    resolutions[day] = resolutions.get(day, 0) + 1
            active_breaches = (
                db.scalar(
                    select(func.count())
                    .select_from(SlaAlert)
                    .where(
                        SlaAlert.grievance_id.in_(ids),
                        SlaAlert.department_id == str(dep),
                        SlaAlert.active_slot == 1,
                        SlaAlert.kind == "actual_breach",
                    )
                )
                or 0
            )
            reviewed_groups = (
                db.scalar(
                    select(func.count())
                    .select_from(DuplicatePair)
                    .where(
                        DuplicatePair.department_id == str(dep),
                        DuplicatePair.first_id.in_(ids),
                        DuplicatePair.state != "pending",
                    )
                )
                or 0
            )
        else:
            active_breaches = 0
            reviewed_groups = 0
        return {
            "total": len(rows),
            "status": status_counts,
            "priority": priority_counts,
            "resolutions": resolutions,
            "active_breaches": active_breaches,
            "overdue": overdue,
            "reviewed_groups": reviewed_groups,
        }


@router.get("/department-totals")
def department_totals(actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        is_admin = authorize(db, actor.id, "system.manage_configuration").allowed
        if is_admin:
            depts = list(db.scalars(select(Department).order_by(Department.external_id, Department.name)))
        else:
            depts = list(
                db.scalars(
                    select(Department)
                    .join(UserRole, UserRole.department_id == Department.id)
                    .where(UserRole.user_id == actor.id)
                    .distinct()
                    .order_by(Department.external_id, Department.name)
                )
            )
            depts = [
                d
                for d in depts
                if authorize(db, actor.id, "grievance.read_department", department_id=d.id).allowed
            ]
        out = []
        for d in depts:
            cnt = (
                db.scalar(
                    select(func.count()).select_from(
                        cases.visible(db, actor.id, d.id).subquery()
                    )
                )
                or 0
            )
            out.append({"code": d.external_id, "department": d.name, "count": cnt})
        return out


@router.get("/departments/{dep}/cases/{gid}/tasks")
def case_tasks(dep: UUID, gid: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        if db.scalar(cases.visible(db, actor.id, str(dep)).where(Grievance.id == str(gid))) is None:
            raise cases.hidden()
        return [
            tasks.view(db, task)
            for task in db.scalars(
                select(DepartmentTask)
                .where(DepartmentTask.grievance_id == str(gid))
                .order_by(DepartmentTask.deadline, DepartmentTask.id)
            )
        ]


@router.get("/departments/{dep}/my-tasks")
def my_tasks(dep: UUID, actor: Actor, sessions: Sessions, limit: Limit = 25, offset: Offset = 0):
    with cases.transaction(sessions) as db:
        if not all(
            authorize(db, actor.id, code, department_id=str(dep)).allowed
            for code in ("grievance.update_department", "grievance.read_department")
        ):
            raise cases.hidden()
        rows = db.scalars(
            select(DepartmentTask)
            .join(Grievance, Grievance.id == DepartmentTask.grievance_id)
            .join(Category, Category.id == Grievance.category_id)
            .where(
                DepartmentTask.owner_id == actor.id,
                DepartmentTask.department_id == str(dep),
                Grievance.sensitive_snapshot.is_(False),
                Grievance.identity_hiding_snapshot.is_(False),
                Category.is_sensitive.is_(False),
                Category.is_identity_hiding.is_(False),
            )
            .order_by(DepartmentTask.deadline, DepartmentTask.id)
            .limit(limit)
            .offset(offset)
        )
        return [tasks.view(db, task) for task in rows]


@router.post("/cases/{gid}/tasks", status_code=201)
def create_task(
    gid: UUID, body: tasks.TaskCreate, actor: Actor, sessions: Sessions, request: Request
):
    with cases.transaction(sessions, write=True) as db:
        return tasks.create(db, actor.id, str(gid), body, request.state.correlation_id)


@router.post("/tasks/{key}/decision")
def decide_task(
    key: UUID, body: tasks.TaskDecision, actor: Actor, sessions: Sessions, request: Request
):
    with cases.transaction(sessions, write=True) as db:
        return tasks.step(db, actor.id, str(key), body, request.state.correlation_id)


@router.post("/tasks/{key}/handoff")
def handoff_task(
    key: UUID, body: tasks.TaskHandoff, actor: Actor, sessions: Sessions, request: Request
):
    with cases.transaction(sessions, write=True) as db:
        return tasks.handoff(db, actor.id, str(key), body, request.state.correlation_id)


@router.get("/tasks/{key}/history")
def task_history(key: UUID, actor: Actor, sessions: Sessions):
    with cases.transaction(sessions) as db:
        task = db.get(DepartmentTask, str(key))
        if (
            task is None
            or task.owner_id != actor.id
            or not authorize(
                db, actor.id, "grievance.update_department", department_id=task.department_id
            ).allowed
        ):
            raise cases.hidden()
        cases.visible(db, actor.id, task.department_id)
        tasks.check_scope(db, task.grievance_id)
        return [
            dict(
                version=event.version,
                action=event.action,
                department=event.department_id,
                requested_department=event.requested_department_id,
            )
            for event in db.scalars(
                select(DepartmentTaskEvent)
                .where(DepartmentTaskEvent.task_id == task.id)
                .order_by(DepartmentTaskEvent.version)
            )
        ]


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
                Grievance.reference.label("reference"),
                AuditEvent.correlation_id,
                AuditEvent.action,
                AuditEvent.outcome,
                AuditEvent.reason_code,
            )
            .outerjoin(
                Grievance,
                (AuditEvent.target_type == "grievance") & (AuditEvent.target_id == Grievance.id),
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
