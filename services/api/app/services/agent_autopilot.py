"""Lab-only case progression. Resolution and acceptance require human decisions."""

import logging
import os
from uuid import uuid4

from sqlalchemy import select

from app.models import Category, Grievance, GrievanceDraft, User
from app.services import casework, live_cases
from app.services.authorization import authorize
from app.services.privacy import load_category_policy
from app.services.release_locks import advance_domains, lock_domains

DUTY_EMAIL = "duty@phase9.example.com"
logger = logging.getLogger(__name__)


def agent_autopilot_enabled() -> bool:
    return os.environ.get("SAMADHAN_AGENT_AUTOPILOT") == "approved" and bool(
        os.environ.get("SAMADHAN_OFFICER_LAB")
    )


def start_autopilot_pipeline(
    grievance_id: str, correlation_id: str | None = None, *, sessions, expected_version: int
) -> None:
    if not agent_autopilot_enabled():
        return
    try:
        progress_case(sessions, grievance_id, correlation_id or str(uuid4()), expected_version)
    except Exception as exc:
        # Never log SQL parameters, complaint data or credentials from a failed write.
        logger.error("Autopilot transaction failed (%s)", type(exc).__name__)


def progress_case(sessions, grievance_id, correlation, expected_version):
    # Serialize against officer decisions. A retry cannot replace an existing assignment.
    with casework.transaction(sessions, write=True) as db:
        domains = lock_domains(db)
        row = db.get(Grievance, grievance_id)
        if (
            row is None
            or row.version != expected_version
            or row.status not in {"awaiting_human_review", "routed"}
        ):
            return
        if not row.category_id or not row.source_draft_id:
            return
        policy, department = load_category_policy(db, row.category_id)
        if (
            not department
            or policy.human_review_required
            or row.sensitive_snapshot is not False
            or row.identity_hiding_snapshot is not False
        ):
            return
        category = db.get(Category, row.category_id)
        dep = live_cases.effective_department(db, category, row.taluka)
        duty = db.scalar(select(User.id).where(User.email == DUTY_EMAIL, User.is_active.is_(True)))
        if (
            not dep
            or not duty
            or not authorize(db, duty, "department.manage_assignments", department_id=dep).allowed
        ):
            return
        if db.scalar(casework.visible(db, duty, dep).where(Grievance.id == row.id)) is None:
            return

        def advance(action, **fields):
            command = casework.Command(action=action, version=row.version, confirmed=True, **fields)
            casework.apply_locked(db, duty, row.id, dep, command, correlation, automated=True)

        if row.status == "awaiting_human_review":
            draft = db.get(GrievanceDraft, row.source_draft_id)
            if (
                row.version != 1
                or draft.classification_state != "classified"
                or draft.proposed_category_id != row.category_id
                or draft.human_review_required is not False
            ):
                return
            advance("route", category=category.id, note="Routed using the verified category.")
        else:
            if row.human_review_required or row.department_id != dep:
                return
            prior = casework.latest(db, row.id, "assign")
            if not prior or prior.action != "route" or prior.version != row.version:
                return
        if row.human_review_required or row.department_id != dep:
            raise casework.conflict()
        advance("assign", officer=duty, note="Automated duty assignment.")
        advance("start", note="Investigation opened automatically. Officer findings pending.")
        advance_domains(db, domains)
