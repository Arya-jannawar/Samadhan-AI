"""Department dependency, closure, and hand-off checks through the officer API."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_casework import lab as lab
from test_casework import send
from test_draft_api import citizen

from app.models import Category, Grievance, Role, UserRole


def test_parallel_dependencies_and_handoff_loop(lab, monkeypatch):
    s = lab
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "apps/officer-portal/dev"))
    from desk_operations import router

    s.c.app.include_router(router, prefix="/api/v1")
    senior = citizen(s.c, "senior")
    senior_id = s.c.get("/api/v1/auth/me", headers=senior).json()["id"]
    with Session(s.db) as db, db.begin():
        row = db.get(Grievance, s.gid)
        row.status, row.department_id, row.category_id = "routed", s.dep, s.cat
        row.sensitive_snapshot = row.identity_hiding_snapshot = False
        category = db.get(Category, s.cat)
        category.is_sensitive = category.is_identity_hiding = False
        manager = db.scalar(select(Role.id).where(Role.code == "department_admin"))
        admin = db.scalar(select(Role.id).where(Role.code == "system_admin"))
        db.add_all([
            UserRole(user_id=s.actor, role_id=manager, scope_type="department", department_id=s.other_dep),
            UserRole(user_id=senior_id, role_id=manager, scope_type="department", department_id=s.other_dep),
            UserRole(user_id=senior_id, role_id=admin, scope_type="global"),
        ])
    root = "/api/v1/casework"

    def create(kind, dep, deps=()):
        body = dict(kind=kind, department=dep, owner=s.actor, dependencies=list(deps),
                    deadline=(datetime.now(UTC) + timedelta(days=2)).isoformat())
        result = s.c.post(f"{root}/cases/{s.gid}/tasks", json=body, headers=s.staff)
        assert result.status_code == 201, result.text
        return result.json()["id"]

    def decision(key, action, version, headers):
        return s.c.post(f"{root}/tasks/{key}/decision", headers=headers,
                        json=dict(action=action, version=version))

    pipe = create("pipe_repair", s.dep)
    road = create("road_repair", s.other_dep, [pipe])
    light = create("streetlight_inspection", s.dep)
    assert decision(road, "start", 1, s.staff).status_code == 409
    assert decision(light, "start", 1, s.staff).status_code == 200
    assert decision(pipe, "start", 1, s.owner).status_code == 404
    assert decision(pipe, "start", 1, s.staff).status_code == 200
    assert decision(pipe, "complete", 2, s.staff).status_code == 200
    assert decision(road, "start", 1, s.staff).status_code == 200

    assert send(s, "assign", 1, officer=s.actor).status_code == 200
    assert send(s, "start", 2).status_code == 200
    assert send(s, "resolve", 3, note="Fictional inspection").status_code == 409

    check = create("site_inspection", s.dep)
    path = f"{root}/tasks/{check}/handoff"
    outgoing = s.c.post(path, headers=s.staff, json=dict(version=1, department=s.other_dep, owner=s.actor))
    assert outgoing.status_code == 200, outgoing.text
    incoming = s.c.post(path, headers=s.staff,
                        json=dict(version=2, department=s.dep, owner=s.actor, senior=senior_id))
    assert incoming.status_code == 200, incoming.text
    assert incoming.json()["status"] == "intervention"
    assert incoming.json()["owner"] == senior_id
    assert incoming.json()["department"] == s.other_dep
    assert decision(check, "start", 3, senior).status_code == 409
    history = s.c.get(f"{root}/tasks/{check}/history", headers=senior)
    assert [row["action"] for row in history.json()] == ["created", "transferred", "loop_stopped"]
    assert history.json()[-1]["requested_department"] == s.dep
    assert decision(check, "resume", 3, senior).status_code == 200
    assert decision(check, "start", 4, senior).status_code == 200
    assert decision(check, "complete", 5, senior).status_code == 200
    assert decision(light, "complete", 2, s.staff).status_code == 200
    assert decision(road, "complete", 2, s.staff).status_code == 200
    assert send(s, "resolve", 3, note="Fictional inspection").status_code == 200
