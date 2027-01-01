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


def test_citizen_before_and_officer_after_evidence_flow(lab):
    from app.api.v1.attachments import router as attachments_router

    s = lab
    s.c.app.include_router(router, prefix="/api/v1")
    s.c.app.include_router(attachments_router, prefix="/api/v1")
    with Session(s.db) as db, db.begin():
        category = db.get(Category, s.cat)
        category.is_sensitive = category.is_identity_hiding = False
        case = db.get(Grievance, s.gid)
        case.department_id, case.category_id, case.status = s.dep, s.cat, "in_progress"
        case.sensitive_snapshot = case.identity_hiding_snapshot = False

    # 1. Existing case with no before photo shows None and allows authorized reviewer to request one.
    ev_url = s.case + "/evidence"
    initial = s.c.get(ev_url, headers=s.staff)
    assert initial.status_code == 200
    assert initial.json()["before"] is None
    assert initial.json()["before_requested"] is False

    req = s.c.post(s.case + "/request-before-photo", headers=s.staff)
    assert req.status_code == 200 and req.json() == {"requested": True}
    assert s.c.post(s.case + "/request-before-photo", headers=s.owner).status_code in {403, 404}

    # 2. Citizen uploads requested before photo with consented location; precise coordinates hidden from citizen view.
    citizen_case_url = f"/api/v1/supporting-files/cases/{s.gid}/before-photo"
    status_res = s.c.get(citizen_case_url, headers=s.owner)
    assert status_res.status_code == 200
    assert status_res.json()["before_requested"] is True
    assert status_res.json()["evidence"] is None

    before_up = s.c.post(
        citizen_case_url,
        headers=s.owner,
        json={
            "media": "image/png",
            "data": PNG,
            "captured_at": "2026-12-31T08:00:00Z",
            "capture_source": "camera",
            "location_status": "reused",
            "coarse_locality": "Nanded Central",
            "latitude": 19.13827,
            "longitude": 77.32104,
            "accuracy_m": 18.5,
        },
    )
    assert before_up.status_code == 201, before_up.text
    citizen_view = before_up.json()
    assert "precise_latitude" not in citizen_view
    assert "precise_longitude" not in citizen_view
    assert citizen_view["coarse_latitude"] == 19.14
    assert citizen_view["coarse_longitude"] == 77.32

    # Preserves original before evidence (cannot overwrite).
    assert s.c.post(
        citizen_case_url,
        headers=s.owner,
        json={"media": "image/png", "data": PNG, "location_status": "unavailable"},
    ).status_code == 409

    # 3. Officer captures after photo with denied GPS fallback; unauthorized user is rejected.
    after_url = s.case + "/after-photo"
    assert s.c.post(
        after_url,
        headers=s.owner,
        json={"media": "image/png", "data": PNG, "location_status": "declined"},
    ).status_code in {403, 404}

    after_res = s.c.post(
        after_url,
        headers=s.staff,
        json={
            "media": "image/png",
            "data": PNG,
            "captured_at": None,
            "capture_source": "upload",
            "location_status": "declined",
        },
    )
    assert after_res.status_code == 201, after_res.text
    assert after_res.json()["location_status"] == "declined"
    assert after_res.json()["precise_latitude"] is None

    # 4. Authorized reviewer sees both linked to the same grievance, including restricted precise coords on before.
    bundle = s.c.get(ev_url, headers=s.staff).json()
    assert bundle["before"]["precise_latitude"] == 19.13827
    assert bundle["before"]["precise_longitude"] == 77.32104
    assert bundle["after"]["id"] == after_res.json()["id"]
    dl = s.c.get(f"{ev_url}/{bundle['before']['id']}/download", headers=s.staff)
    assert dl.status_code == 200 and dl.content == base64.b64decode(PNG)


def test_citizen_draft_before_photo_links_on_confirmation(lab):
    from app.api.v1.attachments import router as attachments_router
    from app.models.field_review import GrievanceEvidence

    s = lab
    s.c.app.include_router(attachments_router, prefix="/api/v1")
    draft_res = s.c.post(
        "/api/v1/grievance-drafts",
        headers=s.owner,
        json={"complaint_text": "Broken water pipe near school", "language": "en"},
    )
    assert draft_res.status_code == 201, draft_res.text
    draft_id = draft_res.json()["id"]

    up = s.c.post(
        f"/api/v1/supporting-files/drafts/{draft_id}/before-photo",
        headers=s.owner,
        json={
            "media": "image/png",
            "data": PNG,
            "capture_source": "upload",
            "location_status": "unavailable",
        },
    )
    assert up.status_code == 201, up.text
    assert up.json()["location_status"] == "unavailable"
    assert "precise_latitude" not in up.json()
    with Session(s.db) as db:
        ev = db.get(GrievanceEvidence, up.json()["id"])
        assert ev is not None and ev.draft_id == draft_id


def test_saved_evidence_creates_independent_review_and_blocks_self_or_reuse_approval(lab):
    from test_casework import citizen

    from app.api.v1.attachments import router as attachments_router
    from app.api.v1.live_policy import router as live_router
    from app.models import Role, UserRole

    s = lab
    s.c.app.include_router(router, prefix="/api/v1")
    s.c.app.include_router(attachments_router, prefix="/api/v1")
    s.c.app.include_router(live_router, prefix="/api/v1")

    senior = citizen(s.c, "senior_reviewer")
    senior_id = s.c.get("/api/v1/auth/me", headers=senior).json()["id"]
    with Session(s.db) as db, db.begin():
        category = db.get(Category, s.cat)
        category.is_sensitive = category.is_identity_hiding = False
        case = db.get(Grievance, s.gid)
        case.department_id, case.category_id, case.status = s.dep, s.cat, "in_progress"
        case.sensitive_snapshot = case.identity_hiding_snapshot = False
        admin = db.scalar(select(Role.id).where(Role.code == "system_admin"))
        manager = db.scalar(select(Role.id).where(Role.code == "department_admin"))
        db.add_all([
            UserRole(user_id=senior_id, role_id=admin, scope_type="global"),
            UserRole(user_id=senior_id, role_id=manager, scope_type="department", department_id=s.dep),
        ])

    distinct_after = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    # 1. Citizen uploads before evidence; officer uploads distinct after evidence.
    before_res = s.c.post(
        f"/api/v1/supporting-files/cases/{s.gid}/before-photo",
        headers=s.owner,
        json={"media": "image/png", "data": PNG, "capture_source": "camera", "location_status": "unavailable", "coarse_locality": "Wazirabad"},
    )
    assert before_res.status_code == 201, before_res.text
    after_res = s.c.post(
        f"{s.case}/after-photo",
        headers=s.staff,
        json={"media": "image/png", "data": distinct_after, "capture_source": "camera", "location_status": "declined", "coarse_locality": "Wazirabad"},
    )
    assert after_res.status_code == 201, after_res.text

    # 2. Officer saves comparison for independent review using existing evidence IDs and observations.
    req_id = str(uuid4())
    payload = {
        "request_id": req_id,
        "case_version": 1,
        "before_evidence_id": before_res.json()["id"],
        "after_evidence_id": after_res.json()["id"],
        "reported_match": "uncertain",
        "changed_regions": 12,
        "officer_notes": {
            "changed": "Leakage stopped and trench patched",
            "matches": "Same street corner landmark",
            "suspicious": "",
            "uncertain": "Lighting is dim",
        },
    }
    created = s.c.post(f"{s.case}/field-reviews", headers=s.staff, json=payload)
    assert created.status_code == 201, created.text
    rec = created.json()
    assert rec["exact_reuse"] is False
    assert rec["officer_notes"]["changed"] == "Leakage stopped and trench patched"
    assert "suspicious" not in rec["officer_notes"]
    # Idempotent replay with same request_id returns the exact same review.
    assert s.c.post(f"{s.case}/field-reviews", headers=s.staff, json=payload).json() == rec
    # Ownership mismatch (swapped sides) is hidden/rejected.
    bad = s.c.post(
        f"{s.case}/field-reviews",
        headers=s.staff,
        json=payload | {"request_id": str(uuid4()), "before_evidence_id": after_res.json()["id"]},
    )
    assert bad.status_code == 404

    # 3. Uploader cannot approve their own saved review; independent senior reviewer sees both photos, notes, and records verdict.
    assert s.c.post(f"/api/v1/live/verify/{rec['id']}", headers=s.staff, json={"approved": True}).status_code == 404
    listed = s.c.get(f"{s.case}/field-reviews", headers=senior)
    assert listed.status_code == 200 and len(listed.json()) == 1
    assert listed.json()[0]["officer_notes"]["matches"] == "Same street corner landmark"
    assert s.c.get(f"{s.case}/field-reviews/{rec['id']}/before", headers=senior).content == base64.b64decode(PNG)
    assert s.c.get(f"{s.case}/field-reviews/{rec['id']}/after", headers=senior).content == base64.b64decode(distinct_after)

    verdict = s.c.post(f"/api/v1/live/verify/{rec['id']}", headers=senior, json={"approved": True})
    assert verdict.status_code == 200, verdict.text
    assert verdict.json()["saved"] is True
    from app.services.live_cases import Verdict
    with Session(s.db) as db:
        v = db.get(Verdict, rec["id"])
        assert v is not None and v.approved is True

    # 4. Exact reuse of before photo as after_evidence_id is flagged and cannot be approved.
    reused_after = s.c.post(
        f"{s.case}/after-photo",
        headers=s.staff,
        json={"media": "image/png", "data": PNG, "capture_source": "upload", "location_status": "declined"},
    )
    assert reused_after.status_code == 201
    reused_review = s.c.post(
        f"{s.case}/field-reviews",
        headers=s.staff,
        json={
            "request_id": str(uuid4()),
            "case_version": 1,
            "before_evidence_id": before_res.json()["id"],
            "after_evidence_id": reused_after.json()["id"],
            "reported_match": "exact",
            "changed_regions": 0,
        },
    )
    assert reused_review.status_code == 201 and reused_review.json()["exact_reuse"] is True
    assert s.c.post(
        f"/api/v1/live/verify/{reused_review.json()['id']}",
        headers=senior,
        json={"approved": True},
    ).status_code == 409
