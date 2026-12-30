"""Explicit, versioned work under a confirmed grievance in the officer lab."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.models import Category, Grievance, GrievanceDraft
from app.models.department_task import DepartmentTask, DepartmentTaskEvent
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.casework import conflict, hidden, visible

WorkKind = Literal["pipe_repair", "road_repair", "streetlight_inspection", "site_inspection"]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: WorkKind
    department: UUID
    owner: UUID
    deadline: AwareDatetime
    dependencies: list[UUID] = Field(default_factory=list, max_length=16)


class TaskDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True, ge=1)
    action: Literal["start", "complete", "resume"]


class TaskHandoff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True, ge=1)
    department: UUID
    owner: UUID
    senior: UUID | None = None


def _allowed(db, actor, permission, department=None):
    return authorize(db, actor, permission, department_id=department).allowed


def _owner(db, actor, department):
    return all(_allowed(db, actor, permission, department) for permission in (
        "grievance.read_department", "grievance.update_department",
    ))


def _manage(db, actor, department):
    return _allowed(db, actor, "department.manage_assignments", department)


def check_scope(db, gid):
    row = db.scalar(select(Grievance)
        .join(Category, Category.id == Grievance.category_id)
        .join(GrievanceDraft, Grievance.source_draft_id == GrievanceDraft.id).where(
        Grievance.id == gid,
        GrievanceDraft.state == "confirmed",
        GrievanceDraft.owner_id == Grievance.owner_id,
        GrievanceDraft.confirmed_by_id == Grievance.owner_id,
        Grievance.sensitive_snapshot.is_(False),
        Grievance.identity_hiding_snapshot.is_(False),
        Category.is_sensitive.is_(False),
        Category.is_identity_hiding.is_(False),
    ))
    if row is None or row.department_id is None:
        raise hidden()
    return row


def _event(db, task, actor, action, correlation, requested_department=None):
    audit = append_audit(db, AuditInput(
        "HUMAN", actor, "case.task", "grievance", task.grievance_id,
        "succeeded", action, correlation,
    ))
    db.add(DepartmentTaskEvent(
        audit_id=audit.id, task_id=task.id, version=task.version, action=action,
        department_id=task.department_id, owner_id=task.owner_id,
        requested_department_id=requested_department,
    ))


def _ready(db, task):
    if not task.dependencies:
        return True
    count = db.scalar(select(func.count()).select_from(DepartmentTask).where(
        DepartmentTask.grievance_id == task.grievance_id,
        DepartmentTask.id.in_(task.dependencies), DepartmentTask.status == "completed",
    ))
    return count == len(task.dependencies)


def view(db, task):
    return dict(
        id=task.id, grievance=task.grievance_id, kind=task.kind, department=task.department_id,
        owner=task.owner_id, deadline=task.deadline, status=task.status,
        version=task.version, dependencies=task.dependencies, ready=_ready(db, task),
    )


def create(db, actor, gid, body, correlation):
    parent = check_scope(db, gid)
    dep = str(body.department)
    if (
        not _manage(db, actor, parent.department_id)
        or not _manage(db, actor, dep)
        or not _owner(db, str(body.owner), dep)
        or db.scalar(visible(db, actor, parent.department_id).where(Grievance.id == gid)) is None
    ):
        raise hidden()
    if parent.status not in ("routed", "in_progress", "reopened"):
        raise conflict()
    count = db.scalar(select(func.count()).select_from(DepartmentTask).where(
        DepartmentTask.grievance_id == gid,
    ))
    if count >= 40:
        raise conflict()
    deps = [str(key) for key in body.dependencies]
    existing = set(db.scalars(select(DepartmentTask.id).where(
        DepartmentTask.grievance_id == gid, DepartmentTask.id.in_(deps),
    )))
    # New tasks can depend only on earlier tasks of this grievance, yielding a DAG.
    if len(existing) != len(deps):
        raise conflict()
    task = DepartmentTask(grievance_id=gid, department_id=dep, owner_id=str(body.owner),
                          kind=body.kind, deadline=body.deadline, dependencies=deps,
                          status="pending", version=1)
    db.add(task)
    db.flush()
    _event(db, task, actor, "created", correlation)
    return view(db, task)


def _assigned(db, actor, key):
    task = db.get(DepartmentTask, key)
    if task is None:
        raise hidden()
    parent = check_scope(db, task.grievance_id)
    if task.owner_id != actor or not _owner(db, actor, task.department_id):
        raise hidden()
    if parent.status not in ("routed", "in_progress", "reopened"):
        raise conflict()
    return task


def step(db, actor, key, body, correlation):
    task = _assigned(db, actor, key)
    states = {
        "start": ("pending", "active", "started"),
        "complete": ("active", "completed", "completed"),
        "resume": ("intervention", "pending", "resumed"),
    }
    previous, current, action = states[body.action]
    if task.version != body.version or task.status != previous or (
        body.action == "start" and not _ready(db, task)
    ):
        raise conflict()
    if body.action == "resume" and not _allowed(db, actor, "system.manage_configuration"):
        raise hidden()
    task.status = current
    task.version += 1
    _event(db, task, actor, action, correlation)
    return view(db, task)


def handoff(db, actor, key, body, correlation):
    task = _assigned(db, actor, key)
    current, target = task.department_id, str(body.department)
    if not _manage(db, actor, current) or not _manage(db, actor, target):
        raise hidden()
    if target == current or task.status != "pending" or task.version != body.version:
        raise conflict()
    # Starting work resets the no-progress chain. Pending hand-offs alone never do.
    last_progress = db.scalar(select(func.max(DepartmentTaskEvent.version)).where(
        DepartmentTaskEvent.task_id == key,
        DepartmentTaskEvent.action.in_(("started", "resumed")),
    )) or 1
    visited = set(db.scalars(select(DepartmentTaskEvent.department_id).where(
        DepartmentTaskEvent.task_id == key, DepartmentTaskEvent.version >= last_progress,
    )))
    if target in visited:
        senior = str(body.senior)
        if not (_allowed(db, senior, "system.manage_configuration") and _owner(db, senior, current)):
            raise hidden()
        task.owner_id = senior
        task.status = "intervention"
        action = "loop_stopped"
    else:
        owner = str(body.owner)
        if not _owner(db, owner, target):
            raise hidden()
        task.department_id = target
        task.owner_id = owner
        action = "transferred"
    task.version += 1
    _event(db, task, actor, action, correlation, target)
    return view(db, task)
