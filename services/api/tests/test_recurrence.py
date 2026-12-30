"""Recurrence tests use ordinary, scoped fictional reports."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session
from test_casework import lab as lab
from test_registration import confirm, make_preview

from app.core.errors import DomainError
from app.models import Category, Grievance, GrievanceStatusEvent
from app.models.duplicates import DuplicatePair
from app.services.recurrence import recurrence_candidates


def test_recurrence_requires_time_resolution_scope_and_duplicate_review(lab):
    s = lab
    created = datetime(2025, 1, 1, tzinfo=UTC)

    def register():
        draft, token = make_preview(s.c, s.owner, "Fictional pipe leak")
        response = confirm(s.c, s.owner, draft, token)
        assert response.status_code == 200
        return response.json()["id"]

    recent_id = register()
    repeated_id = register()
    with Session(s.db) as db, db.begin():
        category = db.get(Category, s.cat)
        category.is_sensitive = False
        category.is_identity_hiding = False
        for key, days in [(s.gid, 0), (recent_id, 2), (repeated_id, 100)]:
            report = db.get(Grievance, key)
            report.category_id = s.cat
            report.department_id = s.dep
            report.locality = "Fictional Crossroads"
            report.taluka = "Test District"
            report.created_at = created + timedelta(days=days)
            report.sensitive_snapshot = False
            report.identity_hiding_snapshot = False
        db.get(Grievance, s.gid).status = "resolved"
        db.add(GrievanceStatusEvent(
            grievance_id=s.gid, previous_status="in_progress", new_status="resolved",
            actor_type="HUMAN", actor_id=s.actor, created_at=created + timedelta(days=1),
            correlation_id=str(uuid4()), reason_code="resolved",
        ))
    with Session(s.db) as db, db.begin():
        items = recurrence_candidates(db, s.actor, s.dep)["items"]
        assert [[item.id for item in candidate["evidence"]] for candidate in items] == [
            [s.gid, repeated_id],
        ]
        assert items[0]["evidence"][0].locality == "Fictional Crossroads"
        first, second = sorted((s.gid, repeated_id))
        db.add(DuplicatePair(
            department_id=s.dep, first_id=first, second_id=second,
            first_version=1, second_version=1, state="accepted", assessment={},
        ))
        db.flush()
        assert recurrence_candidates(db, s.actor, s.dep)["items"] == []
        with pytest.raises(DomainError) as forbidden:
            recurrence_candidates(db, db.get(Grievance, s.gid).owner_id, s.dep)
        assert forbidden.value.status_code == 403
