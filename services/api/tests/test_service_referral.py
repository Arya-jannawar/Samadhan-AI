"""Tests for authorized service referral endpoints and ownership checks."""

from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_registration import confirm, make_preview

from app.api.v1 import casework
from app.models import Category, Department
from app.models.casework import IntakeReferral


def test_service_referral_authorized_unauthorized_and_sensitive_guards(auth_context):
    client, engine = auth_context
    client.app.include_router(casework.router, prefix="/api/v1")
    owner = citizen(client, "ref-owner")
    other = citizen(client, "ref-other")

    draft_id, token = make_preview(client, owner)
    created = confirm(client, owner, draft_id, token).json()
    gid, version = created["id"], created["version"]

    with Session(engine) as db, db.begin():
        dep = Department(name="Public Works", external_id="D-PWD")
        db.add(dep)
        db.flush()
        ordinary = Category(
            name="Road Pothole",
            external_id="C-ROAD",
            responsible_department_id=dep.id,
            is_sensitive=False,
            is_identity_hiding=False,
        )
        sensitive = Category(
            name="Sensitive Matter",
            external_id="C-SENS",
            responsible_department_id=dep.id,
            is_sensitive=True,
            is_identity_hiding=True,
        )
        db.add_all([ordinary, sensitive])
        db.flush()
        ordinary_id = ordinary.id
        sensitive_id = sensitive.id

    # 1. Unauthorized user cannot view or submit referral (404)
    assert client.get(f"/api/v1/casework/mine/{gid}/referral", headers=other).status_code == 404
    assert (
        client.post(
            f"/api/v1/casework/mine/{gid}/referral",
            headers=other,
            json={"version": version, "category": ordinary_id, "consent": True},
        ).status_code
        == 404
    )

    # 2. Owner sees only ordinary (non-sensitive) services
    res = client.get(f"/api/v1/casework/mine/{gid}/referral", headers=owner)
    assert res.status_code == 200
    data = res.json()
    assert data["selected"] is None
    assert [o["id"] for o in data["options"]] == [ordinary_id]

    # 3. Sensitive category cannot be referred
    bad = client.post(
        f"/api/v1/casework/mine/{gid}/referral",
        headers=owner,
        json={"version": version, "category": sensitive_id, "consent": True},
    )
    assert bad.status_code == 403

    # 4. Valid referral records IntakeReferral
    ok = client.post(
        f"/api/v1/casework/mine/{gid}/referral",
        headers=owner,
        json={"version": version, "category": ordinary_id, "consent": True},
    )
    assert ok.status_code == 200
    assert ok.json() == {"recorded": True}

    with Session(engine) as db:
        ref = db.get(IntakeReferral, gid)
        assert ref is not None
        assert ref.category_id == ordinary_id

    # 5. Subsequent GET shows selected and empty options
    after = client.get(f"/api/v1/casework/mine/{gid}/referral", headers=owner)
    assert after.status_code == 200
    assert after.json() == {"selected": ordinary_id, "options": []}
