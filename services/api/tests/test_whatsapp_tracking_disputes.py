"""Acceptance tests for Feature 7: WhatsApp grievance tracking, disputes, and reopening."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_whatsapp_cloud import cloud as cloud
from test_whatsapp_cloud import inbound, pair

from app.models import AuditEvent, Category, Department, Grievance, User
from app.models.casework import CaseDecision
from app.models.department_task import DepartmentTask
from app.models.field_review import FieldReview
from app.models.sla import SlaClock


def _create_case(client, db_engine, owner_headers, text_msg, mid_prefix):
    assert (
        inbound(
            client,
            f"{mid_prefix}-1",
            f"{text_msg}. Locality: Deccan, Taluka: Haveli, 2026-12-28",
        ).status_code
        == 200
    )
    assert inbound(client, f"{mid_prefix}-2", "CONFIRM").status_code == 200
    cases = client.get("/api/v1/grievances", headers=owner_headers).json()
    return cases[0]


def test_natural_language_tracking_disambiguation_sla_and_tasks(cloud, auth_context):
    client, out = cloud
    owner = citizen(client, "wa-f7-track")
    other = citizen(client, "wa-f7-other")
    assert inbound(client, "f7-p1", pair(client, owner)).status_code == 200

    # Create two ordinary grievances
    c1 = _create_case(client, auth_context[1], owner, "Water pipe leaking", "f7-c1")
    c2 = _create_case(client, auth_context[1], owner, "Streetlight broken", "f7-c2")
    assert c1["id"] != c2["id"]

    with Session(auth_context[1]) as db, db.begin():
        owner_user = db.scalar(select(User).where(User.email == "wa-f7-track@example.com"))
        dep = Department(id="dep-f7-1", external_id="DEP-F7", name="Water Supply")
        cat = Category(
            id="cat-f7-1",
            external_id="CAT-F7",
            name="Water Leakage",
            responsible_department_id=dep.id,
        )
        audit = AuditEvent(
            id=str(uuid4()),
            actor_type="HUMAN",
            actor_id=owner_user.id,
            action="field_review.recorded",
            target_type="grievance",
            target_id=c2["id"],
            outcome="allowed",
            reason="verified",
        )
        db.add_all([dep, cat, audit])
        db.flush()
        db.execute(
            update(Grievance)
            .where(Grievance.sensitive_snapshot.is_(None) | Grievance.identity_hiding_snapshot.is_(None))
            .values(
                sensitive_snapshot=False,
                identity_hiding_snapshot=False,
                department_id=dep.id,
                category_id=cat.id,
            )
        )
        db.add(
            DepartmentTask(
                id="task-f7-1",
                grievance_id=c2["id"],
                department_id=dep.id,
                owner_id=owner_user.id,
                kind="inspection",
                deadline=datetime.now(UTC) + timedelta(days=2),
                status="completed",
                dependencies=[],
                version=1,
            )
        )
        db.add(
            FieldReview(
                id="fv-f7-1",
                grievance_id=c2["id"],
                case_version=1,
                request_id=str(uuid4()),
                audit_id=audit.id,
                created_at=datetime.now(UTC),
                before_photo=b"before",
                after_photo=b"after",
                observations={"note": "fixed"},
            )
        )
        db.add(
            SlaClock(
                grievance_id=c2["id"],
                policy={"days": 5},
                registration=datetime.now(UTC) - timedelta(days=1),
                original_deadline=datetime.now(UTC) + timedelta(days=5),
            )
        )

    # Natural-language tracking with multiple grievances prompts disambiguation
    assert inbound(client, "f7-nl-1", "What is the status of my complaint?").status_code == 200
    assert "Multiple grievances found" in out[-1]["text"]["body"]

    # Selecting "1" returns detailed status with department, work orders, field verification, SLA
    assert inbound(client, "f7-sel-1", "1").status_code == 200
    detail = out[-1]["text"]["body"]
    assert "Status:" in detail and "Department: Water Supply" in detail
    assert "Work orders: 1/1 completed" in detail and "SLA deadline:" in detail

    # Marathi & Hinglish natural-language tracking
    assert inbound(client, "f7-mr-1", "माझ्या तक्रारीची स्थिती काय आहे?").status_code == 200
    assert "अनेक तक्रारी आढळल्या" in out[-1]["text"]["body"]
    assert inbound(client, "f7-hg-1", "Meri complaint ka kya hua?").status_code == 200
    assert "SAM-" in out[-1]["text"]["body"]

    # Another citizen cannot track owner's grievance by reference
    other_phone = "919000000088"
    r = client.post("/api/v1/whatsapp/link", headers=other, json={"phone": "+" + other_phone, "language": "en"})
    assert inbound(client, "f7-p2", "LINK " + r.json()["code"], phone=other_phone).status_code == 200
    assert inbound(client, "f7-enum", f"TRACK {c2['reference']}", phone=other_phone).status_code == 200
    assert "Sign in" in out[-1]["text"]["body"]
    assert "Water Supply" not in out[-1]["text"]["body"]


def test_resolution_dispute_confirmation_reopening_and_portal_sync(cloud, auth_context):
    client, out = cloud
    owner = citizen(client, "wa-f7-disp")
    assert inbound(client, "f7-dp1", pair(client, owner)).status_code == 200
    case = _create_case(client, auth_context[1], owner, "Main road pothole", "f7-dcase")

    # Mark case as resolved with a CaseDecision(action="resolve") as an officer
    with Session(auth_context[1]) as db, db.begin():
        owner_user = db.scalar(select(User).where(User.email == "wa-f7-disp@example.com"))
        dep = Department(id="dep-f7-d", external_id="DEP-F7D", name="Roads")
        cat = Category(
            id="cat-f7-d",
            external_id="CAT-F7D",
            name="Potholes",
            responsible_department_id=dep.id,
        )
        audit = AuditEvent(
            id=str(uuid4()),
            actor_type="HUMAN",
            actor_id=owner_user.id,
            action="casework.resolve",
            target_type="grievance",
            target_id=case["id"],
            outcome="allowed",
            reason="resolved",
        )
        db.add_all([dep, cat, audit])
        db.flush()
        db.execute(
            update(Grievance)
            .where(Grievance.id == case["id"])
            .values(
                sensitive_snapshot=False,
                identity_hiding_snapshot=False,
                department_id=dep.id,
                category_id=cat.id,
                status="resolved",
                version=2,
            )
        )
        db.add(
            CaseDecision(
                id=str(uuid4()),
                grievance_id=case["id"],
                version=2,
                action="resolve",
                department_id=dep.id,
                category_id=cat.id,
                audit_id=audit.id,
                note="Repaired road patch",
                created_at=datetime.now(UTC),
            )
        )

    # Dispute intent triggers confirmation summary (does not immediately reopen)
    assert (
        inbound(
            client,
            "f7-disp-1",
            "The officer marked it resolved, but the pothole is still not solved.",
        ).status_code
        == 200
    )
    assert "CONFIRM" in out[-1]["text"]["body"]
    portal_case = client.get(f"/api/v1/grievances/{case['id']}", headers=owner).json()
    assert portal_case["status"] == "resolved"

    # Explicit CONFIRM submits dispute through casework -> status becomes reopened in DB & portal
    resp = inbound(client, "f7-disp-conf", "CONFIRM")
    assert resp.status_code == 200, resp.text
    assert "reopened" in out[-1]["text"]["body"].lower()
    portal_case_after = client.get(f"/api/v1/grievances/{case['id']}", headers=owner).json()
    assert portal_case_after["status"] == "reopened"

    # Repeated dispute message does not create duplicate dispute or new grievance
    assert inbound(client, "f7-disp-dup", "My problem is still not solved").status_code == 200
    assert "already reopened" in out[-1]["text"]["body"].lower()
    assert len(client.get("/api/v1/grievances", headers=owner).json()) == 1
