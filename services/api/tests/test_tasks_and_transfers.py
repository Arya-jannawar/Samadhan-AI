"""RBAC and option tests for department task assignment and department transfer."""

from sqlalchemy import delete
from sqlalchemy.orm import Session
from test_casework import lab as lab

from app.models import Category, Grievance, Role, UserRole


def test_task_assignment_and_transfer_rbac(lab):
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

        # Second category in second department (s.other_dep)
        cat_b = Category(
            name="Target Service",
            external_id="target_service",
            responsible_department_id=s.other_dep,
            is_sensitive=False,
            is_identity_hiding=False,
            source_payload={"subcategory": "Target Subservice"},
        )
        db.add(cat_b)
        db.flush()
        cat_b_id = cat_b.id

        # Downgrade s.staff to plain `officer` on s.dep (no department.manage_assignments)
        staff_id = s.c.get("/api/v1/auth/me", headers=s.staff).json()["id"]
        officer_role = db.query(Role).filter(Role.code == "officer").one()
        dept_admin_role_id = db.query(Role).filter(Role.code == "department_admin").one().id
        db.execute(delete(UserRole).where(UserRole.user_id == staff_id))
        db.add(UserRole(user_id=staff_id, role_id=officer_role.id, scope_type="department", department_id=s.dep))

    # Plain officer sees no transfer options and cannot assign tasks
    opts_officer = s.c.get(f"/api/v1/casework/departments/{s.dep}/options", headers=s.staff)
    assert opts_officer.status_code == 200
    assert opts_officer.json()["transfers"] == []

    denied_task = s.c.post(
        f"/api/v1/casework/cases/{s.gid}/tasks",
        headers=s.staff,
        json={
            "kind": "road_repair",
            "department": s.dep,
            "owner": staff_id,
            "deadline": "2026-12-31T18:00:00Z",
            "dependencies": [],
        },
    )
    assert denied_task.status_code in {403, 404}

    # Grant Supervisor/Admin (`department_admin`) on both s.dep and s.other_dep
    with Session(s.db) as db, db.begin():
        db.execute(delete(UserRole).where(UserRole.user_id == staff_id))
        db.add(UserRole(user_id=staff_id, role_id=dept_admin_role_id, scope_type="department", department_id=s.dep))
        db.add(UserRole(user_id=staff_id, role_id=dept_admin_role_id, scope_type="department", department_id=s.other_dep))

    opts_sup = s.c.get(f"/api/v1/casework/departments/{s.dep}/options", headers=s.staff)
    assert opts_sup.status_code == 200
    transfers = opts_sup.json()["transfers"]
    assert any(t["id"] == cat_b_id for t in transfers)

    created_task = s.c.post(
        f"/api/v1/casework/cases/{s.gid}/tasks",
        headers=s.staff,
        json={
            "kind": "road_repair",
            "department": s.dep,
            "owner": staff_id,
            "deadline": "2026-12-31T18:00:00Z",
            "dependencies": [],
        },
    )
    assert created_task.status_code == 201, created_task.text
    assert created_task.json()["kind"] == "road_repair"

    transferred = s.c.post(
        f"/api/v1/casework/departments/{s.dep}/cases/{s.gid}/decisions",
        headers=s.staff,
        json={
            "action": "transfer",
            "confirmed": True,
            "version": 1,
            "category": cat_b_id,
            "note": "Reassigning to target department",
        },
    )
    assert transferred.status_code == 200, transferred.text
    assert transferred.json()["department"] == s.other_dep


def test_open_task_blocks_resolve_with_guidance_then_completes_to_citizen_view(lab):
    s = lab
    staff_id = s.c.get("/api/v1/auth/me", headers=s.staff).json()["id"]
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

    # 1. Start investigation (self-assigns + moves to in_progress, version 3)
    started = s.c.post(
        f"{s.case}/decisions",
        headers=s.staff,
        json={"action": "start", "confirmed": True, "version": 1, "note": "Starting work"},
    )
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "in_progress"
    ver = started.json()["version"]

    # 2. Assign an open Pipe repair task
    task_res = s.c.post(
        f"/api/v1/casework/cases/{s.gid}/tasks",
        headers=s.staff,
        json={
            "kind": "pipe_repair",
            "department": s.dep,
            "owner": staff_id,
            "deadline": "2026-12-31T18:00:00Z",
            "dependencies": [],
        },
    )
    assert task_res.status_code == 201, task_res.text
    tid = task_res.json()["id"]

    # 3. Attempting to resolve while Pipe repair is pending returns 409 department_tasks_incomplete
    blocked = s.c.post(
        f"{s.case}/decisions",
        headers=s.staff,
        json={"action": "resolve", "confirmed": True, "version": ver, "note": "Pipe fixed"},
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["type"].endswith("/department_tasks_incomplete")
    assert "Complete the Pipe repair task under Department tasks before submitting a resolution." in blocked.json()["detail"]

    # Unauthorized user (citizen owner or non-owner) cannot start or complete the task
    assert s.c.post(
        f"/api/v1/casework/tasks/{tid}/decision",
        headers=s.owner,
        json={"action": "start", "version": 1},
    ).status_code in {403, 404}

    # 4. Start and complete the Pipe repair task
    t_start = s.c.post(
        f"/api/v1/casework/tasks/{tid}/decision",
        headers=s.staff,
        json={"action": "start", "version": 1},
    )
    assert t_start.status_code == 200, t_start.text
    t_done = s.c.post(
        f"/api/v1/casework/tasks/{tid}/decision",
        headers=s.staff,
        json={"action": "complete", "version": 2},
    )
    assert t_done.status_code == 200, t_done.text

    # 5. Now Submit resolution succeeds, and citizen tracking sees resolved status and note
    resolved = s.c.post(
        f"{s.case}/decisions",
        headers=s.staff,
        json={"action": "resolve", "confirmed": True, "version": ver, "note": "Replaced broken valve and restored water"},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"

    # 6. Repeated submission with stale version returns 409 case_conflict without duplicating resolution
    replay = s.c.post(
        f"{s.case}/decisions",
        headers=s.staff,
        json={"action": "resolve", "confirmed": True, "version": ver, "note": "Replaced broken valve and restored water"},
    )
    assert replay.status_code == 409
    assert replay.json()["type"].endswith("/case_conflict")

    citizen_view = s.c.get(f"/api/v1/casework/mine/{s.gid}/resolutions", headers=s.owner)
    assert citizen_view.status_code == 200, citizen_view.text
    c_json = citizen_view.json()
    assert c_json["status"] == "resolved"
    assert [h["note"] for h in c_json["history"] if h["action"] == "resolve"] == [
        "Replaced broken valve and restored water"
    ]
