"""Tests for RBAC department visibility, priority, escalation, reassignment, and sensitivity."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_registration import confirm, make_preview

from app.api.v1 import casework
from app.models import AuditEvent, Category, Department, Grievance, Role, UserRole
from app.models.sla import SlaAlert
from app.services.casework import compute_case_priority, escalate_overdue_reviews


def test_admin_supervisor_staff_visibility_priority_escalation_and_reassignment(auth_context):
    client, engine = auth_context
    client.app.include_router(casework.router, prefix="/api/v1")

    owner = citizen(client, "rbac-owner")
    admin = citizen(client, "rbac-admin")
    sup = citizen(client, "rbac-sup")
    staff = citizen(client, "rbac-staff")

    admin_id = client.get("/api/v1/auth/me", headers=admin).json()["id"]
    sup_id = client.get("/api/v1/auth/me", headers=sup).json()["id"]
    staff_id = client.get("/api/v1/auth/me", headers=staff).json()["id"]

    # Unconfirmed draft does NOT appear as a registered grievance
    draft_id, token = make_preview(client, owner)
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Grievance)) == 0

    gid = confirm(client, owner, draft_id, token).json()["id"]

    with Session(engine) as db, db.begin():
        d1 = Department(name="Water Supply", external_id="D002")
        d2 = Department(name="Public Works", external_id="D001")
        db.add_all([d1, d2])
        db.flush()
        d1_id, d2_id = d1.id, d2.id

        c_ord = Category(
            name="Water Leak",
            external_id="C003",
            responsible_department_id=d1_id,
            is_sensitive=False,
            is_identity_hiding=False,
        )
        c_pwd = Category(
            name="Road Pothole",
            external_id="C001",
            responsible_department_id=d2_id,
            is_sensitive=False,
            is_identity_hiding=False,
        )
        c_sens = Category(
            name="Sensitive Matter",
            external_id="C017",
            responsible_department_id=d1_id,
            is_sensitive=True,
            is_identity_hiding=True,
        )
        db.add_all([c_ord, c_pwd, c_sens])
        db.flush()
        c_ord_id, c_pwd_id, c_sens_id = c_ord.id, c_pwd.id, c_sens.id

        r_admin = db.scalar(select(Role.id).where(Role.code == "system_admin"))
        r_sup = db.scalar(select(Role.id).where(Role.code == "department_admin"))
        r_off = db.scalar(select(Role.id).where(Role.code == "officer"))

        db.add_all(
            [
                UserRole(user_id=admin_id, role_id=r_admin, scope_type="global", department_id=None),
                UserRole(user_id=admin_id, role_id=r_sup, scope_type="department", department_id=d1_id),
                UserRole(user_id=admin_id, role_id=r_sup, scope_type="department", department_id=d2_id),
                UserRole(user_id=sup_id, role_id=r_sup, scope_type="department", department_id=d1_id),
                UserRole(user_id=sup_id, role_id=r_sup, scope_type="department", department_id=d2_id),
                UserRole(user_id=staff_id, role_id=r_off, scope_type="department", department_id=d1_id),
            ]
        )

        # Route grievance to Water Supply (d1) as ordinary
        g = db.get(Grievance, gid)
        g.category_id = c_ord_id
        g.department_id = d1_id
        g.status = "routed"
        g.sensitive_snapshot = False
        g.identity_hiding_snapshot = False
        g.human_review_required = False
        g.created_at = datetime.now(UTC) - timedelta(hours=30)

    # 1. Department visibility by role
    acc_admin = client.get("/api/v1/casework/access", headers=admin).json()
    assert len(acc_admin["departments"]) == 2
    assert acc_admin["role_scope"] == "admin"

    acc_sup = client.get("/api/v1/casework/access", headers=sup).json()
    assert len(acc_sup["departments"]) == 2
    assert acc_sup["role_scope"] == "supervisor"

    acc_staff = client.get("/api/v1/casework/access", headers=staff).json()
    assert [d["id"] for d in acc_staff["departments"]] == [d1_id]
    assert acc_staff["role_scope"] == "officer"

    # 2. Cross-department access denied for staff
    assert client.get(f"/api/v1/casework/departments/{d2_id}/queue", headers=staff).status_code in (
        403,
        404,
    )

    # 3. Confirmed routed grievance appears in responsible department queue with deterministic priority
    q1 = client.get(f"/api/v1/casework/departments/{d1_id}/queue", headers=staff)
    assert q1.status_code == 200
    assert len(q1.json()["items"]) == 1
    assert q1.json()["items"][0]["priority"] == "LOW"

    # 4. Missed review deadline escalates to supervisor exactly once
    with Session(engine) as db, db.begin():
        assert escalate_overdue_reviews(db, review_window_hours=24) == 1
        assert escalate_overdue_reviews(db, review_window_hours=24) == 0
        assert db.scalar(select(func.count()).select_from(SlaAlert)) == 1

    # 5. Unauthorized reassignment by staff is rejected (404)
    v = q1.json()["items"][0]["version"]
    assert (
        client.post(
            f"/api/v1/casework/departments/{d1_id}/cases/{gid}/decisions",
            headers=staff,
            json={
                "action": "transfer",
                "version": v,
                "confirmed": True,
                "category": c_pwd_id,
                "note": "Unauthorized transfer",
            },
        ).status_code
        == 404
    )

    # 6. Authorized reassignment by supervisor succeeds, preserves ID/history, and is audited
    tr = client.post(
        f"/api/v1/casework/departments/{d1_id}/cases/{gid}/decisions",
        headers=sup,
        json={
            "action": "transfer",
            "version": v,
            "confirmed": True,
            "category": c_pwd_id,
            "note": "Reassigned to Public Works due to road scope",
        },
    )
    assert tr.status_code == 200
    det = client.get(f"/api/v1/casework/departments/{d2_id}/cases/{gid}", headers=sup)
    assert det.status_code == 200
    assert len(det.json()["reassignment_history"]) == 1

    # 7. Sensitive case remains protected from routine queue without explicit mandate,
    #    has HIGH deterministic priority, and retains human_review_required=True
    draft2, tok2 = make_preview(client, owner)
    gid2 = confirm(client, owner, draft2, tok2).json()["id"]
    with Session(engine) as db, db.begin():
        g2 = db.get(Grievance, gid2)
        g2.category_id = c_sens_id
        g2.department_id = d1_id
        g2.sensitive_snapshot = True
        g2.identity_hiding_snapshot = True
        g2.human_review_required = True
        assert compute_case_priority(db, g2, db.get(Category, c_sens_id)) == "HIGH"
    q_sens = client.get(f"/api/v1/casework/departments/{d1_id}/queue", headers=sup).json()
    assert all(i["id"] != gid2 for i in q_sens["items"])
    with Session(engine) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.action == "escalation.review_timeout")
            )
            == 1
        )


def test_confirmed_ordinary_grievance_routes_to_responsible_department_with_priority(auth_context):
    client, engine = auth_context
    client.app.include_router(casework.router, prefix="/api/v1")

    owner = citizen(client, "e2e-owner")
    water_officer = citizen(client, "e2e-water-officer")
    water_officer_id = client.get("/api/v1/auth/me", headers=water_officer).json()["id"]

    with Session(engine) as db, db.begin():
        dep_water = Department(name="Water Supply Department", external_id="D002")
        db.add(dep_water)
        db.flush()
        dep_water_id = dep_water.id
        cat_pipe = Category(
            name="Water Supply",
            external_id="C003",
            responsible_department_id=dep_water_id,
            is_sensitive=False,
            is_identity_hiding=False,
            source_payload={
                "category_id": "C003",
                "subcategory": "Pipeline leakage",
                "default_priority": "HIGH",
                "sla_days": "3",
            },
        )
        db.add(cat_pipe)
        r_off = db.scalar(select(Role.id).where(Role.code == "officer"))
        db.add(
            UserRole(
                user_id=water_officer_id,
                role_id=r_off,
                scope_type="department",
                department_id=dep_water_id,
            )
        )

    # 1. Citizen creates and analyzes an ordinary complaint -> still an unconfirmed draft
    created = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={
            "complaint_text": "Broken water pipe leaking in Ward 5",
            "language": "en",
            "locality": "Ward 5",
            "taluka": "Nanded",
        },
    ).json()
    analyzed = client.post(
        f"/api/v1/grievance-drafts/{created['id']}/analyze",
        headers=owner,
        json={"expected_version": created["version"]},
    ).json()
    assert analyzed["draft"]["classification_state"] == "proposed"

    # Unconfirmed draft is NOT in officer queue
    q_before = client.get(f"/api/v1/casework/departments/{dep_water_id}/queue", headers=water_officer)
    assert q_before.status_code == 200
    assert q_before.json()["items"] == []

    # 2. Citizen previews and explicitly confirms -> routed to D002 with priority HIGH
    pv = client.get(f"/api/v1/grievance-drafts/{created['id']}/preview", headers=owner).json()
    confirmed = confirm(client, owner, pv["draft"], pv["preview_token"])
    assert confirmed.status_code == 200
    g_data = confirmed.json()
    assert g_data["status"] == "routed"

    # 3. Appears immediately in Water Supply officer queue with priority HIGH
    q_after = client.get(f"/api/v1/casework/departments/{dep_water_id}/queue", headers=water_officer)
    assert q_after.status_code == 200
    items = q_after.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == g_data["id"]
    assert items[0]["department"] == dep_water_id
    assert items[0]["priority"] == "HIGH"


def test_water_supply_stopped_and_admin_initial_review_delegation(auth_context):
    client, engine = auth_context
    client.app.include_router(casework.router, prefix="/api/v1")

    owner = citizen(client, "ir-owner")
    admin = citizen(client, "ir-admin")
    officer = citizen(client, "ir-officer")
    admin_id = client.get("/api/v1/auth/me", headers=admin).json()["id"]
    officer_id = client.get("/api/v1/auth/me", headers=officer).json()["id"]

    with Session(engine) as db, db.begin():
        dep_water = Department(name="Water Supply Department", external_id="D002")
        dep_rural = Department(name="Rural Development Department", external_id="D007")
        db.add_all([dep_water, dep_rural])
        db.flush()
        dep_water_id, dep_rural_id = dep_water.id, dep_rural.id
        cat_c004 = Category(
            name="Water Supply",
            external_id="C004",
            responsible_department_id=dep_water_id,
            is_sensitive=False,
            is_identity_hiding=False,
            source_payload={"category_id": "C004", "subcategory": "No water supply"},
        )
        db.add(cat_c004)
        r_admin = db.scalar(select(Role.id).where(Role.code == "system_admin"))
        r_off = db.scalar(select(Role.id).where(Role.code == "officer"))
        db.add_all(
            [
                UserRole(user_id=admin_id, role_id=r_admin, scope_type="global", department_id=None),
                UserRole(
                    user_id=officer_id,
                    role_id=r_off,
                    scope_type="department",
                    department_id=dep_rural_id,
                ),
            ]
        )

    # 1. Clear "Water supply has stopped in my locality." classifies to C004 -> D002
    c_resp = client.post(
        "/api/v1/grievance-drafts",
        headers=owner,
        json={
            "complaint_text": "Water supply has stopped in my locality.",
            "language": "en",
            "locality": "pune",
            "taluka": "haweli",
        },
    ).json()
    an = client.post(
        f"/api/v1/grievance-drafts/{c_resp['id']}/analyze",
        headers=owner,
        json={"expected_version": c_resp["version"]},
    ).json()
    assert an["classification"]["candidate_category_id"] is not None
    assert an["classification"]["recommended_department_id"] == dep_water_id

    # 2. An unclassified/ambiguous confirmed grievance lands in Admin Initial Review
    amb_draft, amb_tok = make_preview(client, owner)
    amb_g = confirm(client, owner, amb_draft, amb_tok).json()
    assert amb_g["status"] == "awaiting_human_review"

    # Officer cannot access admin Initial Review (403)
    assert client.get("/api/v1/casework/intake", headers=officer).status_code == 403

    # Admin sees it in /casework/intake and routes/delegates it to officer in D007
    intake_list = client.get("/api/v1/casework/intake", headers=admin)
    assert intake_list.status_code == 200
    target_item = next(x for x in intake_list.json() if x["id"] == amb_g["id"])

    reviewers = client.get("/api/v1/casework/intake-reviewers", headers=admin).json()
    assert any(r["officer"] == officer_id and r["department"] == dep_rural_id for r in reviewers)

    deleg = client.post(
        f"/api/v1/casework/intake/{amb_g['id']}/delegate",
        headers=admin,
        json={
            "department": dep_rural_id,
            "officer": officer_id,
            "version": target_item["version"],
            "protected_review": True,
        },
    )
    assert deleg.status_code == 200
    assert deleg.json() == {"delegated": True}

    # Now the officer in D007 sees it in their department queue
    q = client.get(f"/api/v1/casework/departments/{dep_rural_id}/queue", headers=officer).json()
    assert any(i["id"] == amb_g["id"] for i in q["items"])


def test_officer_12_departments_denial_and_analytics_endpoints(auth_context):
    client, engine = auth_context
    client.app.include_router(casework.router, prefix="/api/v1")

    officer = citizen(client, "off-12")
    officer_id = client.get("/api/v1/auth/me", headers=officer).json()["id"]

    with Session(engine) as db, db.begin():
        r_off = db.scalar(select(Role.id).where(Role.code == "officer"))
        allowed_ids = []
        for i in range(1, 13):
            dep = Department(name=f"Dept {i:02d}", external_id=f"D{i:03d}")
            db.add(dep)
            db.flush()
            allowed_ids.append(dep.id)
            db.add(
                UserRole(
                    user_id=officer_id,
                    role_id=r_off,
                    scope_type="department",
                    department_id=dep.id,
                )
            )
        extra_dep = Department(name="Dept 13 Unauthorized", external_id="D099")
        db.add(extra_dep)
        db.flush()
        extra_dep_id = extra_dep.id

    acc = client.get("/api/v1/casework/access", headers=officer)
    assert acc.status_code == 200
    assert len(acc.json()["departments"]) == 12
    assert acc.json()["role_scope"] == "officer"

    # Authorized department analytics and totals succeed
    an = client.get(f"/api/v1/casework/departments/{allowed_ids[0]}/analytics", headers=officer)
    assert an.status_code == 200
    assert set(an.json().keys()) >= {"total", "status", "priority", "resolutions", "active_breaches", "overdue", "reviewed_groups"}

    totals = client.get("/api/v1/casework/department-totals", headers=officer)
    assert totals.status_code == 200
    assert len(totals.json()) == 12
    assert all(row["code"] != "D099" for row in totals.json())

    # 13th unauthorized department is denied
    assert client.get(f"/api/v1/casework/departments/{extra_dep_id}/queue", headers=officer).status_code in (403, 404)
    assert client.get(f"/api/v1/casework/departments/{extra_dep_id}/analytics", headers=officer).status_code in (403, 404)


def test_admin_access_excludes_ungranted_departments(auth_context):
    client, engine = auth_context
    client.app.include_router(casework.router, prefix="/api/v1")

    admin_hdr = citizen(client, "scoped-admin")
    admin_id = client.get("/api/v1/auth/me", headers=admin_hdr).json()["id"]

    with Session(engine) as db, db.begin():
        dep_ok = Department(name="Water Supply Department", external_id="D002")
        dep_ungranted = Department(name="Health Inspection Cell", external_id="D026")
        db.add_all([dep_ok, dep_ungranted])
        db.flush()
        dep_ok_id, dep_ungranted_id = dep_ok.id, dep_ungranted.id
        r_sys = db.scalar(select(Role.id).where(Role.code == "system_admin"))
        r_dept = db.scalar(select(Role.id).where(Role.code == "department_admin"))
        db.add(UserRole(user_id=admin_id, role_id=r_sys, scope_type="global", department_id=None))
        db.add(UserRole(user_id=admin_id, role_id=r_dept, scope_type="department", department_id=dep_ok_id))

    acc = client.get("/api/v1/casework/access", headers=admin_hdr)
    assert acc.status_code == 200
    dep_ids = [d["id"] for d in acc.json()["departments"]]
    assert dep_ok_id in dep_ids
    assert dep_ungranted_id not in dep_ids
    assert client.get(f"/api/v1/casework/departments/{dep_ok_id}/queue", headers=admin_hdr).status_code == 200
    assert client.get(f"/api/v1/casework/departments/{dep_ungranted_id}/queue", headers=admin_hdr).status_code == 403
