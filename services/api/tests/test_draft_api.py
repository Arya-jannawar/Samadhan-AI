"""Phase 3B: fictional citizens and disposable migrated databases."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, event, select
from sqlalchemy.orm import Session

from app.models import AuditEvent, GrievanceDraft, Permission, Role, RolePermission, User

BASE = "/api/v1/grievance-drafts"


def citizen(client, name):
    payload = {
        "email": f"{name}@example.com",
        "password": "fictional passphrase 123",
        "display_name": "Fictional",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    token = client.post(
        "/api/v1/auth/login", json={"email": payload["email"], "password": payload["password"]}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    "language,body",
    [
        ("en", "Fictional water issue"),
        ("hi", "काल्पनिक पानी की समस्या"),
        ("mr", "काल्पनिक पाण्याची समस्या English"),
    ],
)
def test_create_and_owner_isolation(auth_context, language, body):
    client, engine = auth_context
    owner = citizen(client, "owner")
    other = citizen(client, "other")
    assert client.post(BASE, json={"complaint_text": body, "language": language}).status_code == 401
    result = client.post(BASE, headers=owner, json={"complaint_text": body, "language": language})
    assert result.status_code == 201
    draft = result.json()
    assert draft["complaint_text"] == body and draft["version"] == 1
    assert draft["state"] == "captured" and draft["human_review_required"] is True
    assert result.headers["cache-control"] == "no-store"
    assert client.get(f"{BASE}/{draft['id']}", headers=other).status_code == 404
    assert (
        client.patch(
            f"{BASE}/{draft['id']}",
            headers=other,
            json={"expected_version": 1, "complaint_text": "changed"},
        ).status_code
        == 404
    )
    assert client.get(BASE, headers=other).json() == []
    with Session(engine) as session:
        assert (
            session.scalar(
                select(AuditEvent).where(AuditEvent.target_id == draft["id"])
            ).target_type
            == "grievance_draft"
        )


def test_validation_pagination_edit_and_abandon(auth_context):
    client, _ = auth_context
    owner = citizen(client, "owner")
    for payload in (
        {"complaint_text": "   ", "language": "en"},
        {"complaint_text": "x", "language": "xx"},
        {"complaint_text": "x", "language": "en", "owner_id": "spoof"},
        {"complaint_text": "x" * 10001, "language": "en"},
    ):
        result = client.post(BASE, headers=owner, json=payload)
        assert result.status_code == 422 and "spoof" not in result.text
    drafts = [
        client.post(
            BASE, headers=owner, json={"complaint_text": f"Fictional {i}", "language": "en"}
        ).json()
        for i in range(3)
    ]
    assert len(client.get(BASE, headers=owner, params={"limit": 2}).json()) == 2
    assert len(client.get(BASE, headers=owner, params={"limit": 2, "offset": 2}).json()) == 1
    path = f"{BASE}/{drafts[0]['id']}"
    edited = client.patch(
        path, headers=owner, json={"expected_version": 1, "locality": "Fictional"}
    )
    assert edited.status_code == 200 and edited.json()["version"] == 2
    assert (
        client.patch(
            path, headers=owner, json={"expected_version": 1, "language": "hi"}
        ).status_code
        == 409
    )
    abandoned = client.post(path + "/abandon", headers=owner, json={"expected_version": 2})
    assert abandoned.status_code == 200 and abandoned.json()["state"] == "abandoned"
    assert (
        client.patch(
            path, headers=owner, json={"expected_version": 3, "language": "hi"}
        ).status_code
        == 409
    )


def test_revocation_disabled_and_audit_failure_rollback(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    with Session(engine) as session:
        role = session.scalar(select(Role).where(Role.code == "citizen"))
        permission = session.scalar(
            select(Permission).where(Permission.code == "grievance.create_own")
        )
        role_id, permission_id = role.id, permission.id
        session.execute(
            delete(RolePermission).where(
                RolePermission.role_id == role.id, RolePermission.permission_id == permission.id
            )
        )
        session.commit()
    assert (
        client.post(
            BASE, headers=owner, json={"complaint_text": "Fictional", "language": "en"}
        ).status_code
        == 403
    )
    with Session(engine) as session:
        session.add(RolePermission(role_id=role_id, permission_id=permission_id))
        session.commit()

    def fail_audit(*args):
        raise RuntimeError("fixture failure")

    event.listen(AuditEvent, "before_insert", fail_audit)
    try:
        assert (
            client.post(
                BASE, headers=owner, json={"complaint_text": "Fictional", "language": "en"}
            ).status_code
            == 500
        )
    finally:
        event.remove(AuditEvent, "before_insert", fail_audit)
    with Session(engine) as session:
        assert session.scalar(select(GrievanceDraft)) is None
        session.scalar(select(User)).is_active = False
        session.commit()
    assert client.get(BASE, headers=owner).status_code == 401


def test_confirmed_draft_not_editable_and_failed_edit_is_atomic(auth_context):
    client, engine = auth_context
    owner = citizen(client, "owner")
    draft = client.post(
        BASE, headers=owner, json={"complaint_text": "Fictional secret complaint", "language": "en"}
    ).json()
    path = f"{BASE}/{draft['id']}"

    def fail_audit(*args):
        raise RuntimeError("fixture failure")

    event.listen(AuditEvent, "before_insert", fail_audit)
    try:
        response = client.patch(
            path, headers=owner, json={"expected_version": 1, "locality": "Fictional"}
        )
        assert response.status_code == 500 and "Fictional secret complaint" not in response.text
    finally:
        event.remove(AuditEvent, "before_insert", fail_audit)
    with Session(engine) as session:
        record = session.get(GrievanceDraft, draft["id"])
        assert record.version == 1 and record.locality is None
        record.state = "confirmed"
        record.confirmed_at = datetime.now(UTC)
        record.confirmed_by_id = record.owner_id
        session.commit()
    assert (
        client.patch(
            path, headers=owner, json={"expected_version": 1, "language": "hi"}
        ).status_code
        == 409
    )
    assert (
        client.post(path + "/abandon", headers=owner, json={"expected_version": 1}).status_code
        == 409
    )
