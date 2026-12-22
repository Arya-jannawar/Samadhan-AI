"""Fictional end-to-end confirmations in disposable migrated databases."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import jwt
import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from test_draft_api import citizen

from app.models import (
    AuditEvent,
    Category,
    Department,
    Grievance,
    GrievanceDraft,
    GrievanceStatusEvent,
    Permission,
    Role,
    RolePermission,
    User,
)
from app.services import grievance_registration

BASE = "/api/v1/grievance-drafts"


def make_preview(client, owner, text="Fictional issue"):
    created = client.post(BASE, headers=owner, json={"complaint_text": text, "language": "en"})
    assert created.status_code == 201
    draft = created.json()
    result = client.get(f"{BASE}/{draft['id']}/preview", headers=owner)
    assert result.status_code == 200
    return draft, result.json()["preview_token"]


def confirm(client, owner, draft, token):
    return client.post(
        f"{BASE}/{draft['id']}/confirm",
        headers=owner,
        json={"expected_version": draft["version"], "confirmed": True, "preview_token": token},
    )


def test_confirmation_retry_tracking_and_isolation(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    other = citizen(client, "other")
    draft, token = make_preview(client, owner)
    result = confirm(client, owner, draft, token)
    assert result.status_code == 200, result.text
    grievance = result.json()
    assert grievance["created_at"].endswith("Z")
    assert grievance["status"] == "awaiting_human_review" and grievance["human_review_required"]
    assert grievance["reference"].startswith("SAM-")
    assert confirm(client, owner, draft, token).json()["id"] == grievance["id"]
    assert client.get(f"/api/v1/grievances/{grievance['id']}", headers=owner).status_code == 200
    assert (
        client.get(
            f"/api/v1/grievances/by-reference/{grievance['reference']}", headers=owner
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/grievances/{grievance['id']}", headers=other).status_code == 404
    assert (
        client.get(
            f"/api/v1/grievances/by-reference/{grievance['reference']}", headers=other
        ).status_code
        == 404
    )
    history = client.get(f"/api/v1/grievances/{grievance['id']}/history", headers=owner)
    assert history.status_code == 200 and len(history.json()) == 1
    assert history.json()[0]["new_status"] == "awaiting_human_review"
    with Session(engine) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Grievance)
                .where(Grievance.source_draft_id == draft["id"])
            )
            == 1
        )
        assert db.scalar(select(func.count()).select_from(GrievanceStatusEvent)) == 1
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.action == "protected.replay", AuditEvent.target_id == draft["id"])
            )
            == 1
        )
        assert (
            db.scalar(select(GrievanceDraft).where(GrievanceDraft.id == draft["id"])).state
            == "confirmed"
        )


def test_stale_preview_explicit_confirmation_and_wrong_owner(auth_context):
    client, _ = auth_context
    owner = citizen(client, "owner")
    other = citizen(client, "other")
    draft, token = make_preview(client, owner)
    assert confirm(client, other, draft, token).status_code == 409
    assert (
        client.post(
            f"{BASE}/{draft['id']}/confirm",
            headers=owner,
            json={"expected_version": 1, "confirmed": 1, "preview_token": token},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{BASE}/{draft['id']}/confirm",
            headers=owner,
            json={"expected_version": 1, "confirmed": False, "preview_token": token},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"{BASE}/{draft['id']}",
            headers=owner,
            json={"expected_version": 1, "taluka": "Fictional"},
        ).status_code
        == 200
    )
    assert confirm(client, owner, draft, token).status_code == 409


def test_reference_collision_is_retried(auth_context, monkeypatch):
    client, engine = auth_context
    owner = citizen(client, "owner")
    with Session(engine) as db:
        db.add(Grievance(reference="SAM-FICTIONAL-COLLISION", status="registered"))
        db.commit()
    values = iter(["SAM-FICTIONAL-COLLISION", "SAM-FICTIONAL-UNIQUE"])
    monkeypatch.setattr(grievance_registration, "tracking_reference", lambda: next(values))
    draft, token = make_preview(client, owner)
    result = confirm(client, owner, draft, token)
    assert result.status_code == 200 and result.json()["reference"] == "SAM-FICTIONAL-UNIQUE"


@pytest.mark.parametrize("target", [AuditEvent, GrievanceStatusEvent])
def test_failure_rolls_back_registration(auth_context, target):
    from sqlalchemy import event

    client, engine = auth_context
    owner = citizen(client, "owner")
    draft, token = make_preview(client, owner)

    def fail(*args):
        raise RuntimeError("fictional failure")

    event.listen(target, "before_insert", fail)
    try:
        assert confirm(client, owner, draft, token).status_code == 500
    finally:
        event.remove(target, "before_insert", fail)
    with Session(engine) as db:
        assert db.get(GrievanceDraft, draft["id"]).state == "captured"
        assert db.scalar(select(func.count()).select_from(Grievance)) == 0
        assert db.scalar(select(func.count()).select_from(GrievanceStatusEvent)) == 0


def test_concurrent_confirmation_creates_one_grievance(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    draft, token = make_preview(client, owner)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: confirm(client, owner, draft, token), range(2)))
    assert all(result.status_code == 200 for result in results), [
        (r.status_code, r.text) for r in results
    ]
    assert results[0].json()["id"] == results[1].json()["id"]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Grievance)) == 1
        assert db.scalar(select(func.count()).select_from(GrievanceStatusEvent)) == 1


@pytest.mark.parametrize("sensitive,identity", [(True, False), (False, True), (None, None)])
def test_restrictive_or_unknown_candidate_is_not_promoted(auth_context, sensitive, identity):
    client, engine = auth_context
    owner = citizen(client, "owner")
    with Session(engine) as db:
        department = Department(
            external_id="fictional-department", name="Fictional", source_payload={}
        )
        db.add(department)
        db.flush()
        db.add(
            Category(
                external_id="fictional-category",
                name="Fictional topic",
                responsible_department_id=department.id,
                is_sensitive=sensitive,
                is_identity_hiding=identity,
                source_payload={},
            )
        )
        db.commit()
    draft, token = make_preview(client, owner, "Fictional topic requires attention")
    result = confirm(client, owner, draft, token)
    assert result.status_code == 200 and result.json()["human_review_required"]
    with Session(engine) as db:
        grievance = db.get(Grievance, result.json()["id"])
        assert grievance.category_id is None and grievance.department_id is None
        assert grievance.sensitive_snapshot is None and grievance.identity_hiding_snapshot is None
        assert grievance.status == "awaiting_human_review"


def test_permission_revocation_and_registration_error_roll_back(auth_context, monkeypatch):
    client, engine = auth_context
    owner = citizen(client, "owner")
    draft, token = make_preview(client, owner)
    with Session(engine) as db:
        role_id = db.scalar(select(Role.id).where(Role.code == "citizen"))
        permission_id = db.scalar(
            select(Permission.id).where(Permission.code == "grievance.create_own")
        )
        db.execute(
            delete(RolePermission).where(
                RolePermission.role_id == role_id, RolePermission.permission_id == permission_id
            )
        )
        db.commit()
    assert confirm(client, owner, draft, token).status_code == 403
    with Session(engine) as db:
        db.add(RolePermission(role_id=role_id, permission_id=permission_id))
        db.commit()

    def fail_reference():
        raise RuntimeError("fictional registration failure")

    monkeypatch.setattr(grievance_registration, "tracking_reference", fail_reference)
    assert confirm(client, owner, draft, token).status_code == 500
    with Session(engine) as db:
        assert db.get(GrievanceDraft, draft["id"]).state == "captured"
        assert db.scalar(select(func.count()).select_from(Grievance)) == 0


def test_current_policy_is_snapshotted_after_preview(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    with Session(engine) as db:
        department = Department(external_id="fictional-d", name="Fictional", source_payload={})
        db.add(department)
        db.flush()
        category = Category(
            external_id="fictional-c",
            name="Fictional topic",
            responsible_department_id=department.id,
            is_sensitive=False,
            is_identity_hiding=False,
            source_payload={},
        )
        db.add(category)
        db.commit()
        category_id = category.id
    draft, _ = make_preview(client, owner)
    with Session(engine) as db:
        row = db.get(GrievanceDraft, draft["id"])
        row.proposed_category_id = category_id
        row.classification_state = "classified"
        db.commit()
    token = client.get(f"{BASE}/{draft['id']}/preview", headers=owner).json()["preview_token"]
    with Session(engine) as db:
        db.get(Category, category_id).is_sensitive = True
        db.commit()
    result = confirm(client, owner, draft, token)
    assert result.status_code == 200 and result.json()["human_review_required"]
    with Session(engine) as db:
        grievance = db.get(Grievance, result.json()["id"])
        assert grievance.sensitive_snapshot is True and grievance.department_id is None


def test_expired_preview_only_allows_authenticated_completed_retry(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    other = citizen(client, "other")
    draft, token = make_preview(client, owner)
    with Session(engine) as db:
        owner_id = db.scalar(select(User.id).where(User.email == "owner@example.com"))
    now = int(datetime.now(UTC).timestamp())
    expired = jwt.encode(
        {
            "sub": owner_id,
            "draft": draft["id"],
            "version": 1,
            "iat": now - 901,
            "exp": now - 1,
            "iss": "samadhan-ai",
            "aud": "samadhan-ai-api:preview",
            "token_type": "draft_preview",
        },
        bytes(range(32)),
        algorithm="HS256",
    )
    assert confirm(client, owner, draft, expired).status_code == 409
    created = confirm(client, owner, draft, token)
    assert created.status_code == 200
    assert confirm(client, owner, draft, expired).json()["id"] == created.json()["id"]
    assert confirm(client, other, draft, expired).status_code == 409
