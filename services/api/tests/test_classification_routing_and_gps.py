"""Focused tests for grievance detection, Category Master routing, and GPS consent privacy."""

import logging
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Category, Department, Grievance
from app.services.classification import classify_local


def _citizen_headers(client, prefix: str) -> dict[str, str]:
    email = f"{prefix}@example.com"
    pw = f"{prefix}-Strong-Password-2026!"
    client.post("/api/v1/auth/register", json={"email": email, "password": pw, "display_name": prefix})
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _seed_master(db: Session) -> tuple[Department, Category, Category, Category]:
    dep_water = Department(id=str(uuid4()), external_id="D002", name="Water Supply")
    dep_roads = Department(id=str(uuid4()), external_id="D001", name="Public Works")
    dep_vig = Department(id=str(uuid4()), external_id="D010", name="Vigilance")
    db.add_all([dep_water, dep_roads, dep_vig])
    db.flush()

    c_pipe = Category(
        id=str(uuid4()),
        external_id="C003",
        name="Water Supply",
        responsible_department_id=dep_water.id,
        is_sensitive=False,
        is_identity_hiding=False,
        source_payload={"category_id": "C003", "subcategory": "Pipeline leakage"},
    )
    c_road = Category(
        id=str(uuid4()),
        external_id="C001",
        name="Roads",
        responsible_department_id=dep_roads.id,
        is_sensitive=False,
        is_identity_hiding=False,
        source_payload={"category_id": "C001", "subcategory": "Potholes"},
    )
    c_sens = Category(
        id=str(uuid4()),
        external_id="C017",
        name="Ethics & Conduct",
        responsible_department_id=dep_vig.id,
        is_sensitive=True,
        is_identity_hiding=True,
        source_payload={"category_id": "C017", "subcategory": "Harassment"},
    )
    db.add_all([c_pipe, c_road, c_sens])
    db.commit()
    return dep_water, c_pipe, c_road, c_sens


def test_classification_routing_and_draft_confirmation_gates(auth_context):
    client, engine = auth_context
    cit_h = _citizen_headers(client, "gps-cls")

    with Session(engine) as db:
        dep_water, c_pipe, c_road, c_sens = _seed_master(db)

        # 1. Greetings do not classify as grievances
        for greet in ("Hello", "नमस्ते", "Good morning"):
            res = classify_local(db, greet, catalog=True)
            assert res.state == "unclassified" and res.candidate_category_id is None

        # 2. Unrelated or malformed text does not classify
        for bad in ("12345", "???", "Nice weather today"):
            res = classify_local(db, bad, catalog=True)
            assert res.state == "unclassified" and res.candidate_category_id is None

        # 3 & 4. Clear complaint maps to Category Master & responsible_department_id
        ok = classify_local(db, "Broken water pipe leaking on Station Road", catalog=True)
        assert ok.state == "proposed"
        assert ok.candidate_category_id == c_pipe.id
        assert ok.recommended_department_id == dep_water.id

        # 5. Conflicting/ambiguous complaint stays unclassified for human review
        amb = classify_local(db, "There is a pothole and a broken water pipe here", catalog=True)
        assert amb.state == "unclassified" and amb.reason == "ambiguous"
        assert amb.human_review_required is True

        # 6. Sensitive complaint stays under human review
        sens = classify_local(db, "Harassment by local official", catalog=True)
        assert sens.state == "proposed" and sens.candidate_category_id == c_sens.id
        assert sens.human_review_required is True
        assert "sensitive" in sens.privacy_reason or "restricted" in sens.privacy_reason

    # 7. Draft analyze does NOT create a live grievance before citizen confirmation
    d = client.post(
        "/api/v1/grievance-drafts",
        headers=cit_h,
        json={"complaint_text": "Broken water pipe leaking", "language": "en", "locality": "Ward 4", "taluka": "Nanded"},
    )
    assert d.status_code == 201
    did = d.json()["id"]
    an = client.post(f"/api/v1/grievance-drafts/{did}/analyze", headers=cit_h, json={"expected_version": 1})
    assert an.status_code == 200
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Grievance)) == 0


def test_gps_consent_rounds_coordinates_and_omits_exact_coords(auth_context, caplog, monkeypatch):
    import httpx

    from app.api.v1 import omnichannel as omni_mod

    omni_mod._GEOCODE_CACHE.clear()
    client, _ = auth_context
    cit_h = _citizen_headers(client, "gps-user")

    seen_params = {}

    def fake_get(url, *, params=None, headers=None, timeout=None):
        seen_params.update(params or {})
        return httpx.Response(
            200,
            json={
                "address": {
                    "suburb": "Vazirabad",
                    "county": "Nanded Taluka",
                    "state_district": "Nanded",
                }
            },
        )

    monkeypatch.setattr(httpx, "get", fake_get)

    # 1. Missing/invalid consent is rejected without calling provider
    bad = client.post(
        "/api/v1/omnichannel/location-consent",
        headers=cit_h,
        json={"consent": "implicit", "latitude": 19.123456, "longitude": 77.654321},
    )
    assert bad.status_code == 422
    assert seen_params == {}

    # 2. Coarsening happens BEFORE reverse geocoding; suggestions returned; raw coords absent
    with caplog.at_level(logging.INFO):
        res = client.post(
            "/api/v1/omnichannel/location-consent",
            headers=cit_h,
            json={
                "consent": "explicit",
                "latitude": 19.123456,
                "longitude": 77.654321,
                "accuracy_m": 45.0,
            },
        )
    assert res.status_code == 200
    assert seen_params["lat"] == "19.12"
    assert seen_params["lon"] == "77.65"
    body = res.json()
    assert body["accepted"] is True
    assert body["broad_latitude"] == 19.12
    assert body["broad_longitude"] == 77.65
    assert body["suggested_locality"] == "Vazirabad"
    assert body["suggested_taluka"] == "Nanded Taluka"
    assert body["suggested_district"] == "Nanded"
    assert body["geocode_status"] == "success"
    assert "19.123456" not in res.text
    assert "77.654321" not in res.text
    assert "19.123456" not in caplog.text
    assert "77.654321" not in caplog.text

    # 3. Empty Nominatim address returns explicit geocode_status="no_result"
    omni_mod._GEOCODE_CACHE.clear()
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: httpx.Response(200, json={"address": {}}))
    empty_res = client.post(
        "/api/v1/omnichannel/location-consent",
        headers=cit_h,
        json={"consent": "explicit", "latitude": 19.333, "longitude": 77.444},
    )
    assert empty_res.status_code == 200
    assert empty_res.json()["geocode_status"] == "no_result"

    # 4. Provider failure falls back safely with geocode_status="unavailable"
    omni_mod._GEOCODE_CACHE.clear()
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: (_ for _ in ()).throw(httpx.ConnectError("down")))
    fallback = client.post(
        "/api/v1/omnichannel/location-consent",
        headers=cit_h,
        json={"consent": "explicit", "latitude": 19.222, "longitude": 77.333},
    )
    assert fallback.status_code == 200
    fb = fallback.json()
    assert fb["geocode_status"] == "unavailable"
    assert fb["suggested_locality"] is None
    assert fb["suggested_taluka"] is None
