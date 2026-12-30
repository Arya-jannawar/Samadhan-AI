"""Private persistence and replay for fictional officer field observations."""

import base64
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_casework import lab as lab

from app.api.v1.field_reviews import router
from app.models import AuditEvent, Category, Grievance
from app.models.field_review import FieldReview

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRVsAAAAASUVORK5CYII="


def test_field_review_retains_photos_checks_scope_and_replays(lab):
    s = lab
    s.c.app.include_router(router, prefix="/api/v1")
    with Session(s.db) as db, db.begin():
        category = db.get(Category, s.cat)
        category.is_sensitive = category.is_identity_hiding = False
        case = db.get(Grievance, s.gid)
        case.department_id, case.category_id, case.status = s.dep, s.cat, "in_progress"
        case.sensitive_snapshot = case.identity_hiding_snapshot = False

    url = s.case + "/field-reviews"
    image = {"media": "image/png", "data": PNG}
    payload = {
        "request_id": str(uuid4()), "case_version": 1, "before": image, "after": image,
        "reported_match": "exact", "changed_regions": 0,
    }
    assert s.c.post(url, headers=s.owner, json=payload).status_code in {403, 404}
    created = s.c.post(url, headers=s.staff, json=payload)
    assert created.status_code == 201, created.text
    recorded = created.json()
    assert recorded["requires_human_review"] and recorded["exact_reuse"]
    assert "data" not in recorded["before"]
    assert s.c.post(url, headers=s.staff, json=payload).json() == recorded
    assert s.c.post(url, headers=s.staff, json=payload | {"changed_regions": 1}).status_code == 409
    assert s.c.post(url, headers=s.staff, json=payload | {
        "request_id": str(uuid4()), "case_version": 2,
    }).status_code == 409
    assert s.c.get(url, headers=s.staff).json() == [recorded]
    download = f"{url}/{recorded['id']}/after"
    assert s.c.get(download, headers=s.owner).status_code in {403, 404}
    result = s.c.get(download, headers=s.staff)
    assert result.content == base64.b64decode(PNG)
    assert result.headers["cache-control"] == "no-store"
    assert result.headers["content-type"] == "application/octet-stream"
    with Session(s.db) as db, db.begin():
        assert db.scalar(select(func.count()).select_from(FieldReview)) == 1
        assert db.scalar(select(func.count()).select_from(AuditEvent).where(
            AuditEvent.action == "case.field_review",
        )) == 1
        assert db.get(Grievance, s.gid).status == "in_progress"
        db.get(Category, s.cat).is_sensitive = True
    assert s.c.get(download, headers=s.staff).status_code == 404
