"""Tests for Initial Review detail, privacy sealing, designation, and routing."""

from sqlalchemy.orm import Session
from test_casework import lab as lab

from app.models import Category, Grievance, Role, User, UserRole


def test_intake_review_privacy_sealing_and_routing(lab):
    s = lab
    with Session(s.db) as db, db.begin():
        # Give owner's second account or staff admin permissions? Use staff as officer, create admin user.
        admin_role = db.query(Role).filter(Role.code == "system_admin").one()
        staff_id = s.c.get("/api/v1/auth/me", headers=s.staff).json()["id"]
        db.add(UserRole(user_id=staff_id, role_id=admin_role.id, scope_type="global", department_id=None))

        cat = db.get(Category, s.cat)
        cat.is_sensitive = False
        cat.is_identity_hiding = False
        case = db.get(Grievance, s.gid)
        case.status = "awaiting_human_review"
        case.department_id = None
        case.category_id = None
        case.sensitive_snapshot = True
        case.identity_hiding_snapshot = True

    # Unauthorized citizen/other user is rejected on API
    assert s.c.get(f"/api/v1/casework/intake/{s.gid}", headers=s.owner).status_code == 403
    assert s.c.get(f"/api/v1/casework/intake/{s.gid}", headers=s.other).status_code == 403
    assert (
        s.c.post(
            f"/api/v1/casework/intake/{s.gid}/decision",
            headers=s.other,
            json={"action": "clarify", "version": 1, "reason": "Need details"},
        ).status_code
        == 403
    )

    # Admin without CaseMandate sees awaiting_initial_routing=True, but complaint_text is sealed on API
    detail = s.c.get(f"/api/v1/casework/intake/{s.gid}", headers=s.staff)
    assert detail.status_code == 200, detail.text
    data = detail.json()
    assert data["awaiting_initial_routing"] is True
    assert data["sealed"] is True
    assert data["complaint_text"] is None
    assert data["citizen_identity_sealed"] is True

    # Clarification keeps it in awaiting_human_review and increments version
    clarify = s.c.post(
        f"/api/v1/casework/intake/{s.gid}/decision",
        headers=s.staff,
        json={"action": "clarify", "version": 1, "reason": "Please add landmark"},
    )
    assert clarify.status_code == 200, clarify.text
    assert clarify.json() == {"status": "awaiting_human_review", "version": 2}

    # Route to category's department removes it from /intake
    routed = s.c.post(
        f"/api/v1/casework/intake/{s.gid}/decision",
        headers=s.staff,
        json={"action": "route", "version": 2, "category": s.cat, "reason": "Verified fixture category"},
    )
    assert routed.status_code == 200, routed.text
    assert routed.json()["status"] == "routed"
    assert routed.json()["department_id"] == s.dep

    intake_list = s.c.get("/api/v1/casework/intake", headers=s.staff).json()
    assert all(item["id"] != s.gid for item in intake_list)

    # Protected case stays hidden from department queue until designated/mandated; once mandated it appears
    queue_before = s.c.get(f"/api/v1/casework/departments/{s.dep}/queue", headers=s.staff).json()
    assert all(item["id"] != s.gid for item in queue_before["items"])
    with Session(s.db) as db, db.begin():
        from app.models.casework import CaseMandate

        staff_id = s.c.get("/api/v1/auth/me", headers=s.staff).json()["id"]
        for perm in ("case.review_initial", "case.handle_sensitive", "case.handle_identity_hidden"):
            db.add(CaseMandate(actor_id=staff_id, grievance_id=s.gid, department_id=s.dep, permission=perm))
    queue = s.c.get(f"/api/v1/casework/departments/{s.dep}/queue", headers=s.staff).json()
    assert any(item["id"] == s.gid for item in queue["items"])
