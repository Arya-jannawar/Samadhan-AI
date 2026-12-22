"""Fail-closed primitives for future trusted grievance workflows, not endpoints."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.policy import PrivacyDecision, evaluate_privacy_policy
from app.models import Grievance, GrievanceDraft
from app.services.authorization import authorize
from app.services.privacy import load_category_policy


def load_authorizable_grievance(session: Session, grievance_id: str) -> Grievance | None:
    """Load persisted relationships; incomplete legacy/unrouted records are not business-accessible.

    This does not authorize an actor. Callers must subsequently use current RBAC and
    privacy checks, inside the same appropriately isolated transaction.
    """
    record = session.scalar(
        select(Grievance)
        .where(Grievance.id == grievance_id)
        .execution_options(populate_existing=True)
    )
    if record is None or not all(
        (record.source_draft_id, record.owner_id, record.category_id, record.department_id)
    ):
        return None
    draft = session.get(GrievanceDraft, record.source_draft_id, populate_existing=True)
    if draft is None or draft.state != "confirmed" or draft.owner_id != record.owner_id:
        return None
    return record


def effective_grievance_privacy(session: Session, grievance: Grievance) -> PrivacyDecision:
    """Deny provider access unless snapshot and present category policy both permit it."""
    current, _ = load_category_policy(session, grievance.category_id)
    snapshot = evaluate_privacy_policy(
        is_sensitive=grievance.sensitive_snapshot,
        is_identity_hiding=grievance.identity_hiding_snapshot,
    )
    if not current.external_processing_allowed or not snapshot.external_processing_allowed:
        return evaluate_privacy_policy(is_sensitive=None, is_identity_hiding=None)
    if grievance.human_review_required is not False:
        return evaluate_privacy_policy(is_sensitive=None, is_identity_hiding=None)
    return snapshot


def load_owned_grievance(session: Session, actor_id: str, grievance_id: str) -> Grievance | None:
    """Allow current authorized owners to access confirmed, possibly unrouted cases."""
    grievance = session.scalar(
        select(Grievance)
        .where(Grievance.id == grievance_id)
        .execution_options(populate_existing=True)
    )
    if grievance is None or grievance.owner_id != actor_id or not grievance.source_draft_id:
        return None
    draft = session.get(GrievanceDraft, grievance.source_draft_id, populate_existing=True)
    if draft is None or draft.state != "confirmed" or draft.owner_id != actor_id:
        return None
    return (
        grievance
        if authorize(session, actor_id, "grievance.read_own", owner_id=grievance.owner_id).allowed
        else None
    )
