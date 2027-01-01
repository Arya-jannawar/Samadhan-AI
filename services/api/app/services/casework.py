"""Isolated case operations. SQLite root transactions serialize authority checks and writes."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, exists, or_, select, text
from sqlalchemy.exc import OperationalError

from app.core.errors import DomainError
from app.models import (
    AuditEvent,
    Category,
    Department,
    Grievance,
    GrievanceDraft,
    GrievanceStatusEvent,
)
from app.models.casework import CaseDecision, CaseMandate
from app.models.department_task import DepartmentTask
from app.models.privacy import AnonymousSubmission
from app.models.sla import SlaAlert, SlaAssessment, SlaClock
from app.services import live_cases as live
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.mock_delivery import enqueue
from app.services.release_locks import advance_domains, lock_domains

INITIAL = "case.review_initial"
SENSITIVE = "case.handle_sensitive"
HIDDEN = "case.handle_identity_hidden"
REASONS = dict(
    route="review_completed",
    transfer="transfer_reviewed",
    assign="officer_assigned",
    start="work_started",
    resolve="resolution_submitted",
    accept="citizen_accepted",
    dispute="citizen_dispute",
)
STATES = dict(
    route="routed",
    transfer="routed",
    start="in_progress",
    resolve="resolved",
    accept="closed",
    dispute="reopened",
)
ALLOWED = dict(
    route={"awaiting_human_review"},
    transfer={"routed", "reopened", "in_progress"},
    assign={"routed", "in_progress", "reopened"},
    start={"routed", "reopened"},
    resolve={"in_progress"},
    accept={"resolved"},
    dispute={"resolved"},
)
EVENTS = dict(
    route="routed",
    transfer="routed",
    start="work_started",
    resolve="resolved",
    accept="closed",
    dispute="citizen_dispute",
)


def hidden():
    return DomainError("case_unavailable", "Case unavailable", 404)


def conflict():
    return DomainError("case_conflict", "Refresh the case before continuing", 409)


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["route", "transfer", "assign", "start", "resolve", "accept", "dispute"]
    version: int = Field(strict=True, ge=1)
    confirmed: bool = Field(strict=True)
    category: UUID | None = None
    officer: UUID | None = None
    resolution: UUID | None = None
    note: str | None = Field(default=None, min_length=1, max_length=2000)

    @model_validator(mode="after")
    def validate_action(self):
        if not self.confirmed or (
            (self.category is not None) != (self.action in ("route", "transfer"))
        ):
            raise ValueError("Explicit decision and matching payload required")
        if (self.officer is not None) != (self.action == "assign"):
            raise ValueError("Assignment target mismatch")
        if (self.resolution is not None) != (self.action in ("accept", "dispute")):
            raise ValueError("Resolution reference mismatch")
        if self.action in ("route", "transfer", "resolve", "dispute") and not self.note:
            raise ValueError("A decision note is required")
        return self


@contextmanager
def transaction(sessions, *, write=False):
    with sessions() as db:
        if db.get_bind().dialect.name != "sqlite":
            raise DomainError("lab_unavailable", "Isolated SQLite required", 503)
        try:
            db.execute(text("BEGIN IMMEDIATE" if write else "BEGIN"))
            yield db
            db.commit()
        except OperationalError as exc:
            db.rollback()
            raise DomainError("case_unavailable", "Reconcile the saved record", 503) from exc


def mandate(actor, dep, permission):
    return exists(
        select(CaseMandate.actor_id).where(
            CaseMandate.actor_id == actor,
            CaseMandate.grievance_id == Grievance.id,
            CaseMandate.department_id == dep,
            CaseMandate.permission == permission,
        )
    ).correlate(Grievance)


def visible(db, actor, dep):
    if not authorize(db, actor, "grievance.read_department", department_id=dep).allowed:
        raise DomainError("access_denied", "Department access required", 403)
    return (
        select(Grievance)
        .outerjoin(GrievanceDraft, Grievance.source_draft_id == GrievanceDraft.id)
        .outerjoin(Category, Category.id == Grievance.category_id)
        .where(
            or_(
                and_(
                    GrievanceDraft.state == "confirmed",
                    GrievanceDraft.owner_id == Grievance.owner_id,
                    GrievanceDraft.confirmed_by_id == Grievance.owner_id,
                ),
                and_(
                    Grievance.source_draft_id.is_(None),
                    Grievance.owner_id == "anonymous-vault",
                    exists(
                        select(AnonymousSubmission.id).where(
                            AnonymousSubmission.grievance_id == Grievance.id
                        )
                    ),
                ),
            ),
            or_(
                Grievance.department_id == dep,
                and_(
                    Grievance.department_id.is_(None),
                    Grievance.status == "awaiting_human_review",
                    mandate(actor, dep, INITIAL),
                ),
            ),
            or_(
                and_(Grievance.sensitive_snapshot.is_(False), Category.is_sensitive.is_(False)),
                mandate(actor, dep, SENSITIVE),
            ),
            or_(
                and_(
                    Grievance.identity_hiding_snapshot.is_(False),
                    Category.is_identity_hiding.is_(False),
                ),
                mandate(actor, dep, HIDDEN),
            ),
        )
    )


def latest(db, gid, action):
    return db.scalar(
        select(CaseDecision)
        .where(
            CaseDecision.grievance_id == gid,
            CaseDecision.action.in_(
                ("assign", "transfer", "route") if action == "assign" else (action,)
            ),
        )
        .order_by(CaseDecision.version.desc())
        .limit(1)
    )


def compute_case_priority(db, row, category=None) -> str:
    """Deterministic priority from SLA policy and Category Master / sensitivity flags."""
    clock = db.get(SlaClock, row.id)
    if clock and isinstance(clock.policy, dict):
        p = str(clock.policy.get("priority") or "").upper()
        if p in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
            return p
    if (
        row.sensitive_snapshot is True
        or row.identity_hiding_snapshot is True
        or (category and (category.is_sensitive or category.is_identity_hiding))
    ):
        return "HIGH"
    if row.human_review_required:
        return "MEDIUM"
    return "LOW"


def escalate_overdue_reviews(
    db, *, review_window_hours: int = 24, now: datetime | None = None
) -> int:
    """Create at most one supervisor escalation alert per grievance past review deadline."""
    current = now or datetime.now(UTC)
    cutoff = current - timedelta(hours=review_window_hours)
    candidates = list(
        db.scalars(
            select(Grievance).where(
                Grievance.status.in_(("awaiting_human_review", "routed")),
                Grievance.department_id.is_not(None),
                Grievance.created_at <= cutoff,
            )
        )
    )
    created = 0
    for row in candidates:
        existing = db.scalar(
            select(SlaAlert.id).where(
                SlaAlert.grievance_id == row.id,
                SlaAlert.department_id == row.department_id,
                SlaAlert.kind == "escalation_review",
                SlaAlert.active_slot == 1,
            )
        )
        if existing is not None:
            continue
        audit_row = append_audit(
            db,
            AuditInput(
                "SYSTEM",
                None,
                "escalation.review_timeout",
                "grievance",
                row.id,
                "succeeded",
                "supervisor_review_timeout",
                str(uuid4()),
            ),
        )
        assessment = SlaAssessment(
            id=str(uuid4()),
            grievance_id=row.id,
            department_id=row.department_id,
            snapshot={"reason": "supervisor_review_timeout"},
            audit_id=audit_row.id,
        )
        db.add(assessment)
        db.flush()
        db.add(
            SlaAlert(
                id=str(uuid4()),
                grievance_id=row.id,
                department_id=row.department_id,
                kind="escalation_review",
                active_slot=1,
                assessment_id=assessment.id,
            )
        )
        created += 1
    return created


def summary(row, db=None):
    base = dict(
        id=row.id,
        reference=row.reference,
        status=row.status,
        version=row.version,
        category=row.category_id,
        department=row.department_id,
        created_at=row.created_at,
        review=row.human_review_required,
    )
    if db is not None:
        cat = db.get(Category, row.category_id) if row.category_id else None
        clock = db.get(SlaClock, row.id)
        esc = db.scalar(
            select(SlaAlert.kind)
            .where(SlaAlert.grievance_id == row.id, SlaAlert.active_slot == 1)
            .order_by(SlaAlert.id.desc())
            .limit(1)
        )
        base["priority"] = compute_case_priority(db, row, cat)
        base["review_deadline"] = (
            clock.original_deadline.isoformat() if clock and clock.original_deadline else None
        )
        base["escalation_status"] = esc
    return base


def effective_flag(snapshot, current):
    if snapshot is True or current is True:
        return True
    if snapshot is False and current is False:
        return False
    return None


def policy_gate(row, category):
    """Category-master-aligned gate for officer UI. Sensitive cases never auto-close."""
    restricted = any(
        flag is not False
        for flag in (
            row.sensitive_snapshot,
            row.identity_hiding_snapshot,
            row.human_review_required,
            category.is_sensitive if category else None,
            category.is_identity_hiding if category else None,
        )
    )
    auto_flag = False
    if category and isinstance(category.source_payload, dict):
        flag = category.source_payload.get("auto_resolution_allowed")
        auto_flag = flag is True or flag == "True"
    same_department = category is not None and category.responsible_department_id == row.department_id
    eligible_policy = auto_flag and same_department and not restricted
    fulfillment = eligible_policy and getattr(category, "external_id", None) in {"C028", "lab-tracking-receipt"}
    if category is None or row.category_id is None:
        reason = "awaiting_classification"
    elif restricted:
        reason = "restricted_category_policy"
    elif auto_flag:
        reason = "routine_auto_resolution_candidate"
    else:
        reason = "human_review_queue"
    return dict(
        reason=reason,
        human_review_required=not fulfillment,
        sensitive=effective_flag(row.sensitive_snapshot, category.is_sensitive if category else None),
        identity_hiding=effective_flag(row.identity_hiding_snapshot, category.is_identity_hiding if category else None),
        auto_resolution_allowed=eligible_policy,
        auto_close_forbidden=not fulfillment,
        advisory_withheld=restricted
        or category is None
        or (category and category.responsible_department_id != row.department_id),
    )


def citizen_case(db, actor, gid):
    from app.services.grievance_resource import load_owned_grievance

    row = load_owned_grievance(db, actor, gid)
    if row is None:
        raise hidden()
    return row


def history(db, gid, citizen=False, limit=25, offset=0):
    query = select(CaseDecision, AuditEvent.actor_type).join(AuditEvent, CaseDecision.audit_id == AuditEvent.id).where(CaseDecision.grievance_id == gid)
    if citizen:
        query = query.where(CaseDecision.action.in_(("resolve", "accept", "dispute")))
    return [
        dict(
            id=d.id,
            action=d.action,
            actor_type=actor_type,
            version=d.version,
            at=d.created_at,
            note=d.note if citizen or d.action in ("resolve", "accept", "dispute") else None,
        )
        for d, actor_type in db.execute(query.order_by(CaseDecision.version.desc()).limit(limit).offset(offset))
    ]


def change(sessions, actor, gid, dep, cmd, correlation, *, routing_service=False):
    with transaction(sessions, write=True) as db:
        return apply_change(db, actor, gid, dep, cmd, correlation, routing_service=routing_service)


def require_target_policy(db, actor, row, cat):
    previous_category = db.get(Category, row.category_id) if row.category_id else None
    for restricted, permission in (
        (cat.is_sensitive, SENSITIVE),
        (cat.is_identity_hiding, HIDDEN),
    ):
        prior = (
            row.sensitive_snapshot if permission == SENSITIVE else row.identity_hiding_snapshot
        )
        previous_flag = getattr(
            previous_category,
            "is_sensitive" if permission == SENSITIVE else "is_identity_hiding",
            None,
        )
        if (
            restricted is not False or prior is not False or previous_flag is not False
        ) and not db.get(CaseMandate, (actor, row.id, live.effective_department(db,cat,row.taluka), permission)):
            raise hidden()
    return previous_category


def apply_change(db, actor, gid, dep, cmd, correlation, *, routing_service=False):
    domains = lock_domains(db)
    result = apply_locked(db, actor, gid, dep, cmd, correlation, routing_service=routing_service)
    advance_domains(db, domains)
    db.flush()
    return result


def apply_locked(db, actor, gid, dep, cmd, correlation, *, routing_service=False, automated=False):
    if db.get_transaction() is None or db.info.get("release_writer_tx") is not db.get_transaction():
        raise ValueError("Case changes require domain locks")
    if automated and cmd.action not in {"route", "assign", "start"}:
        raise hidden()
    citizen = dep is None
    if citizen != (cmd.action in ("accept", "dispute")):
        raise hidden()
    if citizen:
        row = citizen_case(db, actor, gid)
    else:
        row = db.scalar(visible(db, actor, dep).where(Grievance.id == gid))
        if row is None:
            raise hidden()
        permission = (
            "department.manage_assignments"
            if cmd.action in ("assign", "transfer")
            else "grievance.update_department"
        )
        if not authorize(db, actor, permission, department_id=dep).allowed:
            raise hidden()
    if row.version != cmd.version or row.status not in ALLOWED[cmd.action]:
        raise conflict()
    if cmd.action in ("resolve", "accept"):
        open_kinds = list(
            db.scalars(
                select(DepartmentTask.kind)
                .where(
                    DepartmentTask.grievance_id == gid,
                    DepartmentTask.status != "completed",
                )
                .order_by(DepartmentTask.deadline, DepartmentTask.id)
            )
        )
        if open_kinds:
            kind_labels = {
                "pipe_repair": "Pipe repair",
                "road_repair": "Road repair",
                "streetlight_inspection": "Streetlight inspection",
                "site_inspection": "Site inspection",
            }
            names = ", ".join(kind_labels.get(k, k.replace("_", " ").capitalize()) for k in dict.fromkeys(open_kinds))
            step = "accepting" if cmd.action == "accept" else "submitting a resolution"
            raise DomainError(
                "department_tasks_incomplete",
                f"Complete the {names} task under Department tasks before {step}.",
                409,
            )
    previous = row.status
    ordinary_before_transfer = row.human_review_required is False and row.status in ("routed", "in_progress")
    if cmd.action in ("route", "transfer"):
        cat = db.get(Category, str(cmd.category))
        if cat is None or db.get(Department, cat.responsible_department_id) is None:
            raise hidden()
        target_dep = live.effective_department(db,cat,row.taluka)
        if cmd.action == "route":
            if row.department_id is not None or target_dep != dep:
                raise hidden()
        elif (
            row.department_id != dep
            or target_dep == dep
            or not authorize(
                db, actor, "department.manage_assignments", department_id=target_dep
            ).allowed
        ):
            raise hidden()
        previous_category = require_target_policy(db, actor, row, cat)
        if cmd.action=="route" and live.active(db) and cat.external_id in live.active(db).policy["categories"]:
            # Explicit human classification resolves unknown flags, never prior protections.
            if row.sensitive_snapshot is None:
                row.sensitive_snapshot=cat.is_sensitive
            if row.identity_hiding_snapshot is None:
                row.identity_hiding_snapshot=cat.is_identity_hiding
        row.category_id = cat.id
        row.department_id = target_dep
        # A later category decision can tighten the registration snapshot.
        if cat.is_sensitive is not False or (
            previous_category and previous_category.is_sensitive is not False
        ):
            row.sensitive_snapshot = True
        if cat.is_identity_hiding is not False or (
            previous_category and previous_category.is_identity_hiding is not False
        ):
            row.identity_hiding_snapshot = True
        row.human_review_required = not (
            row.sensitive_snapshot is False
            and row.identity_hiding_snapshot is False
            and cat.is_sensitive is False
            and cat.is_identity_hiding is False
        )
    elif cmd.action == "assign":
        target = str(cmd.officer)
        if not authorize(db, target, "grievance.update_department", department_id=dep).allowed:
            raise hidden()
        if db.scalar(visible(db, target, dep).where(Grievance.id == gid)) is None:
            raise hidden()
    elif cmd.action in ("start", "resolve"):
        assignment = latest(db, gid, "assign")
        work=live.current(db,gid)
        if work and work.assignee:
            if work.assignee!=actor:
                raise hidden()
        elif assignment is not None:
            if assignment.assignee_id != actor or assignment.department_id != dep:
                raise hidden()
        elif cmd.action == "resolve":
            raise hidden()
        else:
            # Authorized officer starts an unassigned routed/reopened case: safely self-assign first.
            snapshot_now = live.active(db)
            assign_time = live.clock(snapshot_now) if snapshot_now else datetime.now(UTC)
            assign_audit = append_audit(
                db,
                AuditInput(
                    "SYSTEM" if automated else "HUMAN",
                    None if automated else actor,
                    "case.assign",
                    "grievance",
                    gid,
                    "succeeded",
                    REASONS["assign"],
                    correlation,
                ),
            )
            row.version += 1
            live.transition(
                db,
                row,
                Command(
                    action="assign",
                    version=cmd.version,
                    confirmed=True,
                    officer=UUID(actor),
                    note="Self-assigned on investigation start",
                ),
                automated=automated,
            )
            db.add(
                CaseDecision(
                    grievance_id=gid,
                    version=row.version,
                    action="assign",
                    created_at=assign_time,
                    category_id=row.category_id,
                    department_id=row.department_id,
                    audit_id=assign_audit.id,
                    note="Self-assigned on investigation start",
                    assignee_id=actor,
                )
            )
    else:
        resolution = latest(db, gid, "resolve")
        if resolution is None or resolution.id != str(cmd.resolution):
            raise conflict()
    row.version += 1
    row.status = STATES.get(cmd.action, previous)
    live.transition(db, row, cmd, automated=automated)
    snapshot = live.active(db)
    decision_time = live.clock(snapshot) if snapshot else datetime.now(UTC)
    audit = append_audit(
        db,
        AuditInput(
            "SYSTEM" if automated else "HUMAN",
            None if automated else actor,
            "agent.autopilot" if automated else "case." + cmd.action,
            "grievance",
            gid,
            "succeeded",
            REASONS[cmd.action],
            correlation,
        ),
    )
    db.add(
        CaseDecision(
            grievance_id=gid,
            version=row.version,
            action=cmd.action,
            created_at=decision_time,
            category_id=row.category_id,
            department_id=row.department_id,
            audit_id=audit.id,
            note=cmd.note,
            assignee_id=str(cmd.officer) if cmd.officer else None,
            resolution_id=str(cmd.resolution) if cmd.resolution else None,
        )
    )
    if previous != row.status:
        db.add(
            GrievanceStatusEvent(
                grievance_id=gid,
                previous_status=previous,
                new_status=row.status,
                actor_id=None if automated else actor,
                actor_type="SYSTEM" if automated else "HUMAN",
                correlation_id=correlation,
                reason_code=EVENTS[cmd.action],
                created_at=decision_time,
            )
        )
    if routing_service and ordinary_before_transfer and cmd.action == "transfer":
        from app.services.routing_correction import after_transfer

        after_transfer(db, row, cmd.version, audit.id, correlation)
    kind = {
        "route": "routed",
        "transfer": "routed",
        "assign": "assigned",
        "resolve": "resolution_submitted",
        "accept": "resolution_accepted",
        "dispute": "reopened",
    }.get(cmd.action)
    if kind:
        enqueue(db, gid, kind, audit.id, correlation)
    db.flush()
    return summary(row)
