"""Tests for self-starting unassigned routed cases, resolving, analytics, audit, and citizen sync."""

from sqlalchemy.orm import Session
from test_casework import lab as lab

from app.models import Category, Grievance, Role, UserRole


def test_start_unassigned_resolve_analytics_audit_and_citizen_sync(lab):
    s = lab
    with Session(s.db) as db, db.begin():
        cat = db.get(Category, s.cat)
        cat.is_sensitive = False
        cat.is_identity_hiding = False
        case = db.get(Grievance, s.gid)
        case.department_id = s.dep
        case.category_id = s.cat
        case.status = "routed"
        case.sensitive_snapshot = False
        case.identity_hiding_snapshot = False
        ref = case.reference

        # Grant audit.read to staff via system_admin for verifying Audit Review
        staff_id = s.c.get("/api/v1/auth/me", headers=s.staff).json()["id"]
        admin_role_id = db.query(Role).filter(Role.code == "system_admin").one().id
        db.add(UserRole(user_id=staff_id, role_id=admin_role_id, scope_type="global", department_id=None))

    decisions_url = s.case + "/decisions"

    # 1. Unauthorized users cannot start or resolve
    assert s.c.post(
        decisions_url,
        headers=s.owner,
        json={"action": "start", "confirmed": True, "version": 1},
    ).status_code in {403, 404}
    assert s.c.post(
        decisions_url,
        headers=s.other,
        json={"action": "start", "confirmed": True, "version": 1},
    ).status_code in {403, 404}

    # 2. Authorized officer starts an unassigned routed case -> self-assigns and moves to in_progress
    started = s.c.post(
        decisions_url,
        headers=s.staff,
        json={"action": "start", "confirmed": True, "version": 1},
    )
    assert started.status_code == 200, started.text
    started_data = started.json()
    assert started_data["status"] == "in_progress"
    assert started_data["version"] == 3  # version 1 -> 2 (assign) -> 3 (start)

    # Stale/duplicate start with version=1 is rejected
    assert s.c.post(
        decisions_url,
        headers=s.staff,
        json={"action": "start", "confirmed": True, "version": 1},
    ).status_code == 409

    # Detail shows assignee == staff_id
    detail = s.c.get(s.case, headers=s.staff).json()
    assert detail["assignee"] == staff_id

    # 3. Create an open department task -> blocks resolution (409)
    task = s.c.post(
        f"/api/v1/casework/cases/{s.gid}/tasks",
        headers=s.staff,
        json={
            "kind": "site_inspection",
            "department": s.dep,
            "owner": staff_id,
            "deadline": "2026-12-31T18:00:00Z",
            "dependencies": [],
        },
    )
    assert task.status_code == 201, task.text
    task_id = task.json()["id"]

    blocked = s.c.post(
        decisions_url,
        headers=s.staff,
        json={"action": "resolve", "confirmed": True, "version": 3, "note": "Fixed"},
    )
    assert blocked.status_code == 409

    # Complete task
    assert s.c.post(
        f"/api/v1/casework/tasks/{task_id}/decision",
        headers=s.staff,
        json={"action": "start", "version": 1},
    ).status_code == 200
    assert s.c.post(
        f"/api/v1/casework/tasks/{task_id}/decision",
        headers=s.staff,
        json={"action": "complete", "version": 2},
    ).status_code == 200

    # Empty resolution note rejected
    assert s.c.post(
        decisions_url,
        headers=s.staff,
        json={"action": "resolve", "confirmed": True, "version": 3, "note": ""},
    ).status_code == 422

    # 4. Assigned officer resolves with a note
    resolved = s.c.post(
        decisions_url,
        headers=s.staff,
        json={"action": "resolve", "confirmed": True, "version": 3, "note": "Site inspected and repaired."},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["version"] == 4

    # Duplicate resolve with stale version rejected
    assert s.c.post(
        decisions_url,
        headers=s.staff,
        json={"action": "resolve", "confirmed": True, "version": 3, "note": "Duplicate"},
    ).status_code == 409

    # 5. Analytics resolution-by-date chart and Audit Review both show the resolved case & reference
    analytics = s.c.get(f"/api/v1/casework/departments/{s.dep}/analytics", headers=s.staff).json()
    assert analytics["status"].get("resolved") == 1
    assert sum(analytics["resolutions"].values()) == 1

    audit_rows = s.c.get("/api/v1/casework/admin/audit", headers=s.staff).json()
    assert any(r["action"] == "case.resolve" and r["reference"] == ref for r in audit_rows)

    # 6. Citizen tracking page sees resolved status and resolution note
    citizen_res = s.c.get(f"/api/v1/casework/mine/{s.gid}/resolutions", headers=s.owner).json()
    assert citizen_res["status"] == "resolved"
    assert citizen_res["history"][0]["action"] == "resolve"
    assert citizen_res["history"][0]["note"] == "Site inspected and repaired."
