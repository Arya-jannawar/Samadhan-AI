"""Isolated digital service. Only the new receipt request can be resolved."""

from datetime import UTC, datetime

from sqlalchemy import or_, select

from app.core.errors import DomainError
from app.models import (
    Category,
    ClarificationAnswer,
    Grievance,
    GrievanceDraft,
    GrievanceStatusEvent,
)
from app.models.casework import CaseDecision
from app.models.duplicates import DuplicatePair
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.grievance_resource import effective_grievance_privacy, load_owned_grievance
from app.services.mock_delivery import enqueue

SERVICE = "lab-tracking-receipt"
REQUEST = "Please provide a copy of the tracking document for grievance "


def available(db, owner, parent, category):
    if (
        parent is None
        or category is None
        or parent.status in ("reopened", "awaiting_human_review")
        or parent.category_id == category.id
        or category.external_id != SERVICE
        or category.source_payload.get("auto_resolution_allowed") is not True
        or category.is_sensitive is not False
        or category.is_identity_hiding is not False
        or parent.department_id != category.responsible_department_id
        or not effective_grievance_privacy(db, parent).external_processing_allowed
    ):
        return False
    source = db.get(GrievanceDraft, parent.source_draft_id)
    original_category = db.get(Category, parent.category_id)
    if (
        source is None
        or parent.owner_id != owner
        or source.confirmed_by_id != owner
        or not original_category
        or original_category.responsible_department_id != parent.department_id
    ):
        return False
    return (
        db.scalar(
            select(DuplicatePair.id)
            .where(
                DuplicatePair.state.in_(("pending", "accepted")),
                or_(DuplicatePair.first_id == parent.id, DuplicatePair.second_id == parent.id),
            )
            .limit(1)
        )
        is None
    )


def eligible_category(db, owner, parent):
    if not authorize(db, owner, "grievance.create_own").allowed:
        return None
    category = db.scalar(select(Category).where(Category.external_id == SERVICE))
    return category if available(db, owner, parent, category) else None


def prepare(db, owner, gid, correlation):
    parent = load_owned_grievance(db, owner, gid)
    category = eligible_category(db, owner, parent)
    if category is None:
        raise DomainError("receipt_unavailable", "Service unavailable for this case", 404)
    statement = REQUEST + parent.reference
    return service_draft(db, owner, category, statement, correlation)


def service_draft(db, owner, category, statement, correlation):
    # A repeated click returns the original pending draft.
    prior = db.scalar(
        select(GrievanceDraft).where(
            GrievanceDraft.owner_id == owner,
            GrievanceDraft.proposed_category_id == category.id,
            GrievanceDraft.complaint_text == statement,
            GrievanceDraft.state == "awaiting_citizen_confirmation",
        )
    )
    if prior:
        return prior
    draft = GrievanceDraft(
        owner_id=owner,
        complaint_text=statement,
        language="en",
        classification_state="classified",
        proposed_category_id=category.id,
        human_review_required=False,
        state="awaiting_citizen_confirmation",
    )
    db.add(draft)
    db.flush()
    append_audit(
        db,
        AuditInput(
            "HUMAN",
            owner,
            "protected.mutation",
            "grievance_draft",
            draft.id,
            "succeeded",
            "mutation_completed",
            correlation,
        ),
    )
    return draft


def issue_if_eligible(db, row, draft, correlation):
    if (
        draft.classification_state != "classified"
        or draft.human_review_required is not False
        or not draft.complaint_text.startswith(REQUEST)
        or row.category_id is None
        or draft.proposed_category_id != row.category_id
        or draft.owner_id != row.owner_id
        or draft.confirmed_by_id != row.owner_id
        or draft.state != "confirmed"
        or row.status != "awaiting_human_review"
        or row.version != 1
        or row.sensitive_snapshot is not False
        or row.identity_hiding_snapshot is not False
        or any((draft.locality, draft.taluka))
    ):
        return
    category = db.get(Category, row.category_id)
    reference = draft.complaint_text.removeprefix(REQUEST)
    gid = db.scalar(
        select(Grievance.id).where(
            Grievance.reference == reference, Grievance.owner_id == row.owner_id
        )
    )
    parent = load_owned_grievance(db, row.owner_id, gid) if gid else None
    if not available(db, row.owner_id, parent, category):
        return
    if db.scalar(
        select(ClarificationAnswer.id).where(ClarificationAnswer.draft_id == draft.id).limit(1)
    ):
        return
    if db.scalar(
        select(Grievance.id)
        .where(
            Grievance.owner_id == row.owner_id,
            Grievance.category_id == category.id,
            Grievance.complaint_text == draft.complaint_text,
            Grievance.id != row.id,
        )
        .limit(1)
    ):
        return
    # The durable, owner-readable resolution note IS the requested digital document.
    # Creating it, the system decision and the resolved event is one SQLite transaction.
    record_fulfillment(db, row, category, correlation, "receipt.issue", "tracking_receipt_issued",
                       f"Replacement tracking receipt for original grievance {parent.reference}.")


def record_fulfillment(db, row, category, correlation, action, reason, note):
    audit = append_audit(
        db,
        AuditInput(
            "SYSTEM",
            None,
            action,
            "grievance",
            row.id,
            "succeeded",
            reason,
            correlation,
        ),
    )
    row.department_id = category.responsible_department_id
    db.add(
        CaseDecision(
            grievance_id=row.id,
            version=row.version + 1,
            action="resolve",
            category_id=category.id,
            department_id=row.department_id,
            audit_id=audit.id,
            note=f"{note} Receipt ID: {audit.id}.",
        )
    )
    db.flush()
    db.add(
        GrievanceStatusEvent(
            grievance_id=row.id,
            previous_status=row.status,
            new_status="resolved",
            actor_type="SYSTEM",
            actor_id=None,
            correlation_id=correlation,
            reason_code="resolved",
            created_at=datetime.now(UTC),
        )
    )
    row.version += 1
    row.status = "resolved"
    row.human_review_required = False
    enqueue(db, row.id, "resolution_submitted", audit.id, correlation)
