"""Disposable local rehearsal only. Simulated incident reports, reviewers and clock."""

import json
import sys
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path
from uuid import uuid4

from catalog_sla import CatalogSla
from fictional_authority import EMAIL, lab_path
from judging_duplicates import PHRASES, RehearsalVectors
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import (
    Category,
    Department,
    Grievance,
    GrievanceDraft,
    GrievanceStatusEvent,
    Role,
    User,
)
from app.models.duplicates import DuplicateMandate
from app.schemas.duplicates import Detection, GroupReview
from app.services.duplicates import DuplicateService
from app.services.release_writers import set_role_assignment


def seed(gid):
    folder = Path(lab_path()).parent
    if not (folder / ".browser-scenario").is_file():
        raise ValueError("Disposable browser scenario directory required")
    now = datetime.now(UTC)
    with SessionLocal.begin() as db:
        parent = db.get(Grievance, gid)
        if parent.reference != "PHASE11-TRACE-FIXTURE":
            raise ValueError("Unexpected parent")
        owner, origin = parent.owner_id, parent.department_id
        staff = db.scalar(select(User.id).where(User.email == EMAIL))
        role = db.scalar(select(Role.id).where(Role.code == "department_admin"))
        cat = db.scalar(select(Category).where(Category.external_id == "C009"))
        category, dep = cat.id, cat.responsible_department_id
        name = db.get(Department, dep).name
    with SessionLocal.begin() as db:
        set_role_assignment(db, staff, role, dep, granted=True)
    ids = []
    phrases = PHRASES
    with SessionLocal.begin() as db:
        db.add(DuplicateMandate(actor_id=staff, department_id=dep))
        for i, phrase in enumerate(phrases):
            draft = GrievanceDraft(
                owner_id=owner,
                confirmed_by_id=owner,
                confirmed_at=now,
                state="confirmed",
                proposed_category_id=category,
                language="en",
                complaint_text=phrase,
            )
            db.add(draft)
            db.flush()
            g = Grievance(
                owner_id=owner,
                source_draft_id=draft.id,
                reference=f"DEMO-PARK-{i + 1}",
                language="en",
                complaint_text=phrase,
                status="routed",
                department_id=dep,
                category_id=category,
                sensitive_snapshot=False,
                identity_hiding_snapshot=False,
                human_review_required=False,
                locality="Fictional park",
                taluka="Fictional district",
                created_at=now,
            )
            db.add(g)
            db.flush()
            ids.append(g.id)
            for before, after, who, delta in [
                (None, "registered", owner, 0),
                ("registered", "routed", staff, 1),
            ]:
                db.add(
                    GrievanceStatusEvent(
                        grievance_id=g.id,
                        previous_status=before,
                        new_status=after,
                        reason_code=after,
                        created_at=now + timedelta(seconds=delta),
                        actor_type="HUMAN",
                        actor_id=who,
                        correlation_id=str(uuid4()),
                    )
                )
    with (folder / "fixture-projections.json").open("x", encoding="ascii") as out:
        json.dump(ids, out)
    duplicates = DuplicateService(SessionLocal, RehearsalVectors(folder))
    for a, b in combinations(ids, 2):
        item = next(
            x
            for x in duplicates.detect(staff, a, Detection(), uuid4()).candidates
            if str(x.other_grievance_id) == b
        )
        duplicates.decide(
            staff, str(item.pair_id), item.version, "accept", "same_incident", uuid4()
        )
    group = duplicates.assemble(
        staff,
        GroupReview(
            members=[dict(grievance_id=i, version=1) for i in sorted(ids)], reason="same_incident"
        ),
        uuid4(),
    )
    deadlines = CatalogSla(SessionLocal, clock=lambda: now + timedelta(days=15))
    deadlines.refresh(staff, ids[0], uuid4())
    escalation = deadlines.propose(staff, ids[0], uuid4())
    return dict(
        group=str(group.group_id),
        proposal=str(escalation.id),
        ids=ids,
        origin=origin,
        target_department=dep,
        target_category=category,
        department_name=name,
    )


if __name__ == "__main__":
    print(json.dumps(seed(sys.argv[1])))
