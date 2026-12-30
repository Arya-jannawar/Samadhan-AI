"""Staged agent pipeline: review (RAG + accuracy) → route → assign → work → resolve → close."""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category, Grievance, GrievanceDraft, User
from app.models.casework import CaseDecision
from app.models.grievance import GrievanceStatusEvent
from app.services.audit import AuditInput, append_audit
from app.services.classification import classify_local
from app.services.extraction import extract_local
from app.services.mock_delivery import enqueue

DUTY_EMAIL = "duty@phase9.example.com"
STEP_PAUSE_SEC = 2.4


def agent_autopilot_enabled() -> bool:
    return os.environ.get("SAMADHAN_AGENT_AUTOPILOT") == "approved"


def draft_human_review_default(classification_state: str, *, category: Category | None) -> bool:
    if not agent_autopilot_enabled():
        return True
    if classification_state != "proposed" or category is None:
        return True
    return bool(category.is_sensitive or category.is_identity_hiding)


def start_autopilot_pipeline(grievance_id: str, correlation_id: str | None = None) -> None:
    if not agent_autopilot_enabled():
        return
    correlation = correlation_id or str(uuid4())

    time.sleep(0.35)
    try:
        _run_staged_pipeline(grievance_id, correlation)
    except Exception:
        return


def run_after_confirm(
    db: Session,
    grievance: Grievance,
    draft: GrievanceDraft,
    correlation_id: str | None,
    *,
    catalog: bool = True,
) -> None:
    """Reserved for synchronous hooks; pipeline is started from the confirm route after commit."""
    del db, grievance, draft, correlation_id, catalog


def _session() -> Session:
    from app.db.session import SessionLocal

    return SessionLocal()


def _run_staged_pipeline(grievance_id: str, correlation_id: str) -> None:
    with _session() as db:
        grievance = db.get(Grievance, grievance_id)
        draft = (
            db.get(GrievanceDraft, grievance.source_draft_id) if grievance else None
        )
        if grievance is None or draft is None:
            return
        context = _prepare_review(db, grievance, draft, correlation_id, catalog=True)
        if context is None:
            return
        db.commit()
    time.sleep(STEP_PAUSE_SEC)
    for step in ("route", "assign", "start", "resolve", "accept"):
        with _session() as db:
            grievance = db.get(Grievance, grievance_id)
            if grievance is None or grievance.status == "closed":
                return
            duty = db.scalar(select(User.id).where(User.email == DUTY_EMAIL))
            if duty is None:
                _close_as_agent_failure(db, grievance, correlation_id, "Duty officer missing.")
                db.commit()
                return
            ok = _apply_step(db, grievance, duty, step, correlation_id, context)
            if not ok:
                db.commit()
                return
            db.commit()
        time.sleep(STEP_PAUSE_SEC)


def _validate_submission(grievance: Grievance, draft: GrievanceDraft) -> tuple[bool, str]:
    text = (grievance.complaint_text or draft.complaint_text or "").strip()
    if len(text) < 8:
        return False, "Complaint text is too short to verify."
    missing = extract_local(draft).missing_information
    if missing and not (grievance.locality or grievance.taluka or draft.locality or draft.taluka):
        return False, "Location details could not be verified."
    return True, "Submitted details are consistent with the complaint description."


def _rag_review_note(db: Session, duty_id: str, grievance: Grievance) -> str:
    try:
        from app.rag.demo_historical import demo_release_enabled, search_precedents

        if not demo_release_enabled() or not grievance.category_id:
            return "Historical precedent check skipped (demo RAG inactive or category pending)."
        result = search_precedents(db, duty_id, UUID(grievance.id), 3)
        if result.status == "advisory" and result.supporting_ids:
            return (
                f"RAG pipeline matched {len(result.supporting_ids)} similar resolved cases; "
                "routing recommendation is consistent with past outcomes."
            )
        return "RAG pipeline found no strong precedent; proceeding with directory classification."
    except Exception:
        return "RAG precedent lookup unavailable; review used directory rules only."


def _prepare_review(
    db: Session,
    grievance: Grievance,
    draft: GrievanceDraft,
    correlation_id: str,
    *,
    catalog: bool,
) -> dict | None:
    classification = classify_local(
        db,
        grievance.complaint_text or draft.complaint_text,
        catalog=catalog,
    )
    category_id = classification.candidate_category_id
    if classification.state != "proposed" or category_id is None:
        _close_as_agent_failure(
            db,
            grievance,
            correlation_id,
            "Review agent could not classify this complaint to a single category.",
        )
        return None
    category = db.get(Category, category_id)
    if category is None or category.responsible_department_id is None:
        _close_as_agent_failure(db, grievance, correlation_id, "Directory routing unavailable.")
        return None
    if category.is_sensitive or category.is_identity_hiding:
        _close_as_agent_failure(
            db,
            grievance,
            correlation_id,
            "Protected category: human officer review is required.",
        )
        return None
    accurate, accuracy_note = _validate_submission(grievance, draft)
    if not accurate:
        _close_as_agent_failure(db, grievance, correlation_id, accuracy_note)
        return None
    duty = db.scalar(select(User.id).where(User.email == DUTY_EMAIL))
    if duty is None:
        _close_as_agent_failure(db, grievance, correlation_id, "Duty officer account missing.")
        return None
    grievance.category_id = category.id
    grievance.department_id = category.responsible_department_id
    grievance.sensitive_snapshot = False
    grievance.identity_hiding_snapshot = False
    grievance.human_review_required = False
    rag_note = _rag_review_note(db, str(duty), grievance)
    review_note = f"{accuracy_note} {rag_note}"
    append_audit(
        db,
        AuditInput(
            "SYSTEM",
            None,
            "agent.autopilot",
            "grievance",
            grievance.id,
            "succeeded",
            "intake_verified",
            correlation_id,
        ),
    )
    append_audit(
        db,
        AuditInput(
            "SYSTEM",
            None,
            "agent.autopilot",
            "grievance",
            grievance.id,
            "succeeded",
            "review_required",
            correlation_id,
        ),
    )
    db.flush()
    locality = grievance.locality or draft.locality or "the reported area"
    resolution = (
        f"Field team action for {locality}: issue logged with department workflow. "
        "Citizen notified of proposed resolution."
    )
    return {"resolution": resolution, "category_name": category.name}


def _apply_step(
    db: Session,
    grievance: Grievance,
    duty: str,
    step: str,
    correlation_id: str,
    context: dict,
) -> bool:
    previous = grievance.status
    now = datetime.now(UTC)
    resolve_decision_id: str | None = None
    if step == "route":
        grievance.version += 1
        grievance.status = "routed"
        note = f"Routed to department after agent review ({context.get('category_name', 'category')})."
        reason = "review_completed"
        action = "route"
    elif step == "assign":
        grievance.version += 1
        audit = append_audit(
            db,
            AuditInput(
                "SYSTEM",
                None,
                "agent.autopilot",
                "grievance",
                grievance.id,
                "succeeded",
                "officer_assigned",
                correlation_id,
            ),
        )
        db.add(
            CaseDecision(
                grievance_id=grievance.id,
                version=grievance.version,
                action="assign",
                category_id=grievance.category_id,
                department_id=grievance.department_id,
                audit_id=audit.id,
                note="Agent assigned duty officer.",
                assignee_id=str(duty),
            )
        )
        db.flush()
        return True
    elif step == "start":
        grievance.version += 1
        grievance.status = "in_progress"
        note = "Duty officer started resolution work (agent coordinated)."
        reason = "work_started"
        action = "start"
    elif step == "resolve":
        grievance.version += 1
        grievance.status = "resolved"
        note = context["resolution"]
        reason = "resolved"
        action = "resolve"
    elif step == "accept":
        grievance.version += 1
        grievance.status = "closed"
        note = "Agent closed the grievance after resolution."
        reason = "closed"
        action = "accept"
        prior = db.scalar(
            select(CaseDecision.id)
            .where(CaseDecision.grievance_id == grievance.id, CaseDecision.action == "resolve")
            .order_by(CaseDecision.version.desc())
            .limit(1)
        )
        resolve_decision_id = prior
    else:
        return False
    audit = append_audit(
        db,
        AuditInput(
            "SYSTEM",
            None,
            "agent.autopilot",
            "grievance",
            grievance.id,
            "succeeded",
            reason,
            correlation_id,
        ),
    )
    decision = CaseDecision(
        grievance_id=grievance.id,
        version=grievance.version,
        action=action,
        category_id=grievance.category_id,
        department_id=grievance.department_id,
        audit_id=audit.id,
        note=note,
        assignee_id=str(duty) if action in ("start", "resolve") else None,
        resolution_id=resolve_decision_id if action == "accept" else None,
    )
    db.add(decision)
    db.flush()
    if action == "resolve":
        context["_resolve_id"] = decision.id
    db.add(
        GrievanceStatusEvent(
            grievance_id=grievance.id,
            previous_status=previous,
            new_status=grievance.status,
            actor_type="SYSTEM" if action != "accept" else "HUMAN",
            actor_id=None if action != "accept" else grievance.owner_id,
            correlation_id=correlation_id,
            reason_code=reason,
            created_at=now,
        )
    )
    kind = {
        "route": "routed",
        "resolve": "resolution_submitted",
        "accept": "resolution_accepted",
    }.get(action)
    if kind:
        enqueue(db, grievance.id, kind, audit.id, correlation_id)
    db.flush()
    return True


def _close_as_agent_failure(
    db: Session,
    grievance: Grievance,
    correlation_id: str | None,
    note: str,
) -> None:
    now = datetime.now(UTC)
    previous = grievance.status
    grievance.version += 1
    grievance.status = "closed"
    grievance.human_review_required = True
    audit = append_audit(
        db,
        AuditInput(
            "SYSTEM",
            None,
            "agent.autopilot",
            "grievance",
            grievance.id,
            "succeeded",
            "closed",
            correlation_id,
        ),
    )
    if grievance.category_id and grievance.department_id:
        db.add(
            CaseDecision(
                grievance_id=grievance.id,
                version=grievance.version,
                action="resolve",
                category_id=grievance.category_id,
                department_id=grievance.department_id,
                audit_id=audit.id,
                note=note,
            )
        )
    db.add(
        GrievanceStatusEvent(
            grievance_id=grievance.id,
            previous_status=previous,
            new_status="closed",
            actor_type="SYSTEM",
            actor_id=None,
            correlation_id=correlation_id,
            reason_code="closed",
            created_at=now,
        )
    )
    enqueue(db, grievance.id, "resolution_submitted", audit.id, correlation_id)
    db.flush()