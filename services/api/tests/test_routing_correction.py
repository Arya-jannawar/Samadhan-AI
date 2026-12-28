"""Fictional transfer transactions; organizer CSVs are not required in CI."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_casework import lab, send  # noqa: F401
from test_registration import BASE, confirm

from app.models import Category, Department, Grievance, ImportRun, Role, UserRole
from app.services.review_source import APPROVED_HASHES


@pytest.mark.parametrize(
    "scenario",
    ["fulfilled", "no_target_grant", "policy_revoked", "sensitive_target", "stale_parent"],
)
def test_confirmed_routing_complaint(lab, scenario):  # noqa: F811
    s = lab
    s.c.app.state.routing_service = True
    with Session(s.db) as db, db.begin():
        cat = db.get(Category, s.cat)
        cat.is_sensitive = cat.is_identity_hiding = False
        row = db.get(Grievance, s.gid)
        row.category_id, row.department_id, row.status = s.cat, s.dep, "routed"
        row.human_review_required = row.sensitive_snapshot = row.identity_hiding_snapshot = False
        authority = Department(external_id="D020", name="Coordination fixture")
        db.add(authority)
        db.flush()
        policy = Category(
            external_id="C028",
            name="Coordination",
            responsible_department_id=authority.id,
            is_sensitive=False,
            is_identity_hiding=False,
            source_payload={
                "subcategory": "Complaint routed to wrong department",
                "auto_resolution_allowed": "True",
                "responsible_department_id": "D020",
            },
        )
        target = Category(
            external_id="fixture-target",
            name="Fixture service",
            responsible_department_id=s.other_dep,
            is_sensitive=scenario == "sensitive_target",
            is_identity_hiding=False,
        )
        db.add_all(
            [
                policy,
                target,
                ImportRun(
                    dataset_name="grievance_category_master",
                    checksum=APPROVED_HASHES["grievance_category_master"],
                    record_count=30,
                    status="completed",
                    detail="test",
                ),
            ]
        )
        if scenario != "no_target_grant":
            db.add(
                UserRole(
                    user_id=s.actor,
                    role_id=db.scalar(select(Role.id).where(Role.code == "department_admin")),
                    scope_type="department",
                    department_id=s.other_dep,
                )
            )
        db.flush()
        target_id, policy_id = target.id, policy.id
    url = s.mine + "/routing-draft/" + s.other_dep
    assert s.c.post(url, headers=s.other).status_code == 404
    draft = s.c.post(url, headers=s.owner).json()
    assert s.c.post(url, headers=s.owner).json()["id"] == draft["id"]
    token = s.c.get(f"{BASE}/{draft['id']}/preview", headers=s.owner).json()["preview_token"]
    child = confirm(s.c, s.owner, draft, token).json()
    assert child["status"] == "awaiting_human_review"
    if scenario == "policy_revoked":
        with Session(s.db) as db, db.begin():
            db.get(Category, policy_id).is_identity_hiding = True
    version = 1
    if scenario == "stale_parent":
        assert send(s, "assign", 1, officer=s.actor).status_code == 200
        version = 2
    res = send(
        s, "transfer", version, category=target_id, note="Verified target department in fixture"
    )
    assert res.status_code == (404 if scenario in ("no_target_grant", "sensitive_target") else 200)
    history = s.c.get(
        "/api/v1/casework/mine/" + child["id"] + "/resolutions", headers=s.owner
    ).json()
    assert history["status"] == ("resolved" if scenario == "fulfilled" else "awaiting_human_review")
    if scenario == "fulfilled":
        (decision,) = history["history"]
        assert decision["actor_type"] == "SYSTEM" and "Transfer record:" in decision["note"]
        assert send(s, "transfer", version, category=target_id, note="Repeat").status_code != 200
        assert s.c.get(s.mine + "/resolutions", headers=s.owner).json()["status"] == "routed"
