"""Department-scoped recurrence candidates based on cases and recorded resolutions."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select, type_coerce

from app.models import Category, Grievance, GrievanceStatusEvent
from app.models.duplicates import DuplicatePair
from app.models.grievance import UTCDateTime
from app.services.casework import visible

MIN_INTERVAL = timedelta(days=30)
CASE_LIMIT = 250


@dataclass(frozen=True)
class Observation:
    id: str
    reference: str
    category: str
    locality: str
    taluka: str
    submitted: str


def recurrence_candidates(db, actor: str, department: str) -> dict:
    """Require a later report after an earlier recorded resolution.

    Date and locality are proxies. The result is an inspection suggestion, not
    proof that two reported incidents are independent or share a physical cause.
    """
    resolved_at = (
        select(func.max(GrievanceStatusEvent.created_at))
        .where(
            GrievanceStatusEvent.grievance_id == Grievance.id,
            GrievanceStatusEvent.new_status == "resolved",
            GrievanceStatusEvent.actor_type == "HUMAN",
        )
        .correlate(Grievance)
        .scalar_subquery()
    )
    cases = db.execute(
        visible(db, actor, department)
        .with_only_columns(
            Grievance.id, Grievance.reference,
            type_coerce(Grievance.created_at, UTCDateTime()).label("created_at"), Grievance.locality,
            Grievance.taluka, Grievance.category_id, Category.name,
            type_coerce(resolved_at, UTCDateTime()).label("resolved_at"),
        )
        .where(
            Grievance.department_id == department,
            Grievance.sensitive_snapshot.is_(False),
            Grievance.identity_hiding_snapshot.is_(False),
            Category.is_sensitive.is_(False),
            Category.is_identity_hiding.is_(False),
            db.info.get("live_policy",False) or Category.responsible_department_id == department,
            Grievance.locality.is_not(None),
            Grievance.taluka.is_not(None),
        )
        .order_by(Grievance.created_at.desc(), Grievance.id)
        .limit(CASE_LIMIT + 1)
    ).all()
    ids = [row.id for row in cases[:CASE_LIMIT]]
    linked = {
        (first, second)
        for first, second in db.execute(
            select(DuplicatePair.first_id, DuplicatePair.second_id).where(
                DuplicatePair.department_id == department,
                DuplicatePair.first_id.in_(ids),
                DuplicatePair.second_id.in_(ids),
                DuplicatePair.state.in_(("accepted", "pending")),
            )
        )
    }
    clusters = defaultdict(list)
    for row in cases[:CASE_LIMIT]:
        locality, taluka = (" ".join(value.casefold().split()) for value in (row.locality, row.taluka))
        if locality and taluka:
            clusters[row.category_id, locality, taluka].append(row)

    items = []
    for rows in clusters.values():
        evidence = None
        for index, later in enumerate(rows):
            earlier = next((
                row
                for row in rows[index + 1:]
                if row.resolved_at is not None
                and row.created_at <= row.resolved_at < later.created_at
                and later.created_at - row.created_at >= MIN_INTERVAL
                and tuple(sorted((row.id, later.id))) not in linked
            ), None)
            if earlier is not None:
                evidence = [
                    Observation(row.id, row.reference, row.name, row.locality.strip(),
                                row.taluka.strip(), row.created_at.isoformat())
                    for row in (earlier, later)
                ]
                break
        if evidence:
            items.append({"evidence": evidence})
    return {"items": items, "sample_limited": len(cases) > CASE_LIMIT}
