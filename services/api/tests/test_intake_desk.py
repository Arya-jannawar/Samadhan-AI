"""Sealed referrals, separation of duties and analytics on the real local API."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_casework import lab, send  # noqa: F401

from app.models import AuditEvent, Grievance, Role, UserRole
from app.models.casework import CaseMandate
from app.services.catalog_advisory import spelling_features


def test_sealed_review_lifecycle(lab, monkeypatch):  # noqa: F811
    s = lab
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[3] / "apps/officer-portal/dev")
    )
    from desk_operations import router

    s.c.app.include_router(router, prefix="/api/v1")
    root = "/api/v1/casework"
    initial = root + "/intake"
    delegate = initial + "/" + s.gid + "/delegate"
    addr = s.mine + "/referral"
    analytics = s.queue.replace("/queue", "/analytics")
    request = dict(version=1, consent=True, category=s.cat)
    assert s.c.get(initial, headers=s.owner).status_code == 404
    assert s.c.post(addr, headers=s.other, json=request).status_code == 404
    assert s.c.post(addr, headers=s.owner, json=dict(request, consent=False)).status_code == 409
    assert s.c.post(addr, headers=s.owner, json=request).status_code == 200
    assert s.c.post(addr, headers=s.owner, json=request).status_code == 409
    assert s.c.get(analytics, headers=s.staff).json()["total"] == 0
    assert s.c.get(analytics.replace(s.dep, s.other_dep), headers=s.staff).status_code == 403
    coordinator = s.c.get("/api/v1/auth/me", headers=s.other).json()["id"]
    with Session(s.db) as db, db.begin():
        db.add(
            UserRole(
                user_id=coordinator,
                role_id=db.scalar(select(Role.id).where(Role.code == "system_admin")),
                scope_type="global",
            )
        )
    rows = s.c.get(initial, headers=s.other).json()
    assert len(rows) == 1 and rows[0]["requested_department"] == "Fixture North"
    assert set(rows[0]) == {
        "id",
        "reference",
        "version",
        "submitted",
        "delegated",
        "requested_department",
    }
    body = dict(version=1, department=s.dep, officer=s.actor, protected_review=True)
    for invalid, status in [
        (dict(body, officer=coordinator), 404),
        (dict(body, protected_review=False), 404),
        (dict(body, department=s.other_dep), 409),
        (dict(body, version=2), 409),
    ]:
        assert s.c.post(delegate, headers=s.other, json=invalid).status_code == status
    assert s.c.post(delegate, headers=s.staff, json=body).status_code == 404
    assert s.c.post(delegate, headers=s.other, json=body).status_code == 200
    assert s.c.post(delegate, headers=s.other, json=body).status_code == 409
    detail = s.c.get(s.case, headers=s.staff).json()
    assert detail["statement"] is None and detail["citizen_service"] == "Fixture"
    assert send(s, "route", 1, category=s.cat, note="Verified owner referral").status_code == 200
    assert send(s, "assign", 2, officer=s.actor).status_code == 200
    assert send(s, "start", 3).status_code == 200
    assert send(s, "resolve", 4, note="Fictional verified repair").status_code == 200
    reply = s.c.get(s.mine + "/resolutions", headers=s.owner).json()
    assert reply["department"].startswith("Fixture North") and reply["deadline"] is None
    assert send(s, "accept", 5, resolution=reply["history"][0]["id"]).status_code == 200
    report = s.c.get(analytics, headers=s.staff).json()
    assert report["status"] == {"closed": 1} and sum(report["resolutions"].values()) == 1
    assert s.c.get(initial, headers=s.other).json() == []
    with Session(s.db) as db:
        assert (
            len(db.scalars(select(CaseMandate).where(CaseMandate.grievance_id == s.gid)).all()) == 3
        )
        assert db.get(Grievance, s.gid).identity_hiding_snapshot is not False
        assert set(db.scalars(select(AuditEvent.action).where(AuditEvent.target_id == s.gid))) >= {
            "case.refer",
            "case.delegate",
            "case.route",
            "case.assign",
            "case.start",
            "case.resolve",
            "case.accept",
        }


def test_catalog_spelling_remains_advisory():
    weights = {"word:pipeline": 1, "word:leakage": 1}
    assert "word:pipeline" in spelling_features("pipline", weights)
    assert "word:pipeline" not in spelling_features("water", weights)

def test_reported_onset_and_duplicate_language_probes(monkeypatch):
    from app.services.extraction import reported_start
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "apps/officer-portal/dev"))
    from judging_duplicates import incident_concepts
    assert reported_start("pipe leaking since 2026-10-01").isoformat() == "2026-10-01"
    assert reported_start("दिनांक 2026-10-01").isoformat() == "2026-10-01"
    for ambiguous in ("deadline 2026-10-01", "since 2026-13-01", "since 2026-10-01 since 2026-10-03"):
        assert reported_start(ambiguous) is None
    assert incident_concepts("park lamp broken") == incident_concepts("उद्यान पथदिवा बंद")
    assert incident_concepts("park lamp broken") != incident_concepts("park pipe leaking")
    assert incident_concepts("no usable evidence") is None
