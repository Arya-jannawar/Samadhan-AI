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
