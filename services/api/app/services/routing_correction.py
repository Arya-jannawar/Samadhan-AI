"""C028 lab fulfillment follows an actual, independently authorized department transfer."""

from sqlalchemy import or_, select

from app.core.errors import DomainError
from app.models import (
    Category,
    ClarificationAnswer,
    Department,
    Grievance,
    GrievanceDraft,
    ImportRun,
)
from app.models.duplicates import DuplicatePair
from app.services.authorization import authorize
from app.services.grievance_resource import effective_grievance_privacy, load_owned_grievance
from app.services.review_source import APPROVED_HASHES
from app.services.routine_receipt import record_fulfillment, service_draft

PREFIX = "Correct the department routing for grievance "


def policy(db):
    category = db.scalar(select(Category).where(Category.external_id == "C028"))
    if (
        category is None
        or category.is_sensitive is not False
        or category.is_identity_hiding is not False
    ):
        return None
    source = category.source_payload
    target = db.get(Department, category.responsible_department_id)
    if (
        source.get("subcategory") != "Complaint routed to wrong department"
        or source.get("auto_resolution_allowed") != "True"
        or not target
        or target.external_id != source.get("responsible_department_id")
        or target.external_id != "D020"
    ):
        return None
    if db.scalar(
        select(ImportRun.id).where(
            ImportRun.dataset_name == "grievance_category_master",
            ImportRun.checksum == APPROVED_HASHES["grievance_category_master"],
            ImportRun.status == "completed",
        )
    ):
        return category
    return None


def paired(db, gid):
    return db.scalar(
        select(DuplicatePair.id)
        .where(
            DuplicatePair.state.in_(("pending", "accepted")),
            or_(DuplicatePair.first_id == gid, DuplicatePair.second_id == gid),
        )
        .limit(1)
    )


def targets(db, actor, parent):
    if (
        not parent
        or parent.owner_id != actor
        or parent.status not in ("routed", "in_progress")
        or not parent.department_id
        or not effective_grievance_privacy(db, parent).external_processing_allowed
        or not authorize(db, actor, "grievance.create_own").allowed
        or paired(db, parent.id)
    ):
        return []
    category = policy(db)
    if not category or parent.category_id == category.id:
        return []
    return list(
        db.scalars(
            select(Department)
            .where(Department.id != parent.department_id)
            .order_by(Department.name)
        ).all()
    )


def statement(parent, target, version):
    return (
        f"{PREFIX}{parent.reference} (version {version}) to {target.name} [{target.external_id}]."
    )


def prepare(db, actor, gid, target_id, correlation):
    parent = load_owned_grievance(db, actor, gid)
    destination = next((d for d in targets(db, actor, parent) if d.id == target_id), None)
    if not destination:
        raise DomainError("routing_unavailable", "Routing review unavailable", 404)
    return service_draft(
        db, actor, policy(db), statement(parent, destination, parent.version), correlation
    )


def after_transfer(db, parent, previous_version, transfer_audit, correlation):
    category = policy(db)
    owner = parent.owner_id
    if (
        not category
        or not load_owned_grievance(db, owner, parent.id)
        or not effective_grievance_privacy(db, parent).external_processing_allowed
        or not authorize(db, owner, "grievance.create_own").allowed
        or paired(db, parent.id)
    ):
        return
    destination = db.get(Department, parent.department_id)
    text = statement(parent, destination, previous_version)
    requests = db.scalars(
        select(Grievance).where(
            Grievance.owner_id == owner,
            Grievance.category_id == category.id,
            Grievance.complaint_text == text,
        )
    ).all()
    if len(requests) != 1:
        return
    child = requests[0]
    if db.info.get("live_policy"):
        from app.services.live_cases import active, current

        work = current(db, child.id)
        if (
            not work or work.rule["version"] != active(db).version
            or work.rule["review"] or work.rule["protected"] or work.rule["missing"]
            or work.rule["evidence"] != "original" or work.rule["department"] != "D020"
        ):
            return
    draft = db.get(GrievanceDraft, child.source_draft_id)
    if (
        not draft
        or draft.proposed_category_id != category.id
        or draft.state != "confirmed"
        or draft.owner_id != owner
        or draft.confirmed_by_id != owner
        or draft.classification_state != "classified"
        or draft.human_review_required is not False
        or draft.complaint_text != text
        or draft.locality
        or draft.taluka
        or child.version != 1
        or child.status != "awaiting_human_review"
        or child.sensitive_snapshot is not False
        or child.identity_hiding_snapshot is not False
        or paired(db, child.id)
        or db.scalar(
            select(ClarificationAnswer.id).where(ClarificationAnswer.draft_id == draft.id).limit(1)
        )
    ):
        return
    record_fulfillment(
        db,
        child,
        category,
        correlation,
        "routing.fulfill",
        "routing_corrected",
        f"Verified transfer of {parent.reference} to {destination.name}. Transfer record: {transfer_audit}.",
    )
