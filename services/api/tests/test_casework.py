"""Fictional HTTP actors, fresh SQLite, explicit case-specific grants only."""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from test_draft_api import citizen
from test_registration import confirm, make_preview

from app.api.v1 import casework
from app.core.logging import JsonFormatter
from app.models import Category, Department, Grievance, Role, UserRole
from app.models.casework import CaseDecision, CaseMandate
from app.services import casework as service


@pytest.fixture
def lab(auth_context):
    client, engine = auth_context
    client.app.include_router(casework.router, prefix="/api/v1")
    owner = citizen(client, "owner")
    staff = citizen(client, "staff")
    other = citizen(client, "other")
    staff_id = client.get("/api/v1/auth/me", headers=staff).json()["id"]
    draft, token = make_preview(client, owner)
    gid = confirm(client, owner, draft, token).json()["id"]
    with Session(engine) as db, db.begin():
        a, b = [Department(name=n, external_id=n) for n in ("Fixture North", "Fixture South")]
        db.add_all([a, b])
        db.flush()
        cat = Category(
            name="Fixture",
            external_id="fixture",
            responsible_department_id=a.id,
            is_sensitive=True,
            is_identity_hiding=True,
        )
        db.add(cat)
        db.add(
            UserRole(
                user_id=staff_id,
                role_id=db.scalar(select(Role.id).where(Role.code == "department_admin")),
                scope_type="department",
                department_id=a.id,
            )
        )
        db.flush()
        data = SimpleNamespace(
            c=client,
            db=engine,
            staff=staff,
            owner=owner,
            other=other,
            actor=staff_id,
            gid=gid,
            dep=a.id,
            other_dep=b.id,
            cat=cat.id,
        )
    data.queue = f"/api/v1/casework/departments/{data.dep}/queue"
    data.case = f"/api/v1/casework/departments/{data.dep}/cases/{gid}"
    data.mine = f"/api/v1/casework/mine/{gid}"
    return data


def grant(s, *codes):
    with Session(s.db) as db, db.begin():
        db.add_all(
            [
                CaseMandate(actor_id=s.actor, grievance_id=s.gid, department_id=s.dep, permission=c)
                for c in codes
            ]
        )


def send(s, action, version, **kwargs):
    citizen_action = action in ("accept", "dispute")
    return s.c.post(
        (s.mine if citizen_action else s.case) + "/decisions",
        headers=kwargs.pop("headers", s.owner if citizen_action else s.staff),
        json=dict(action=action, version=version, confirmed=True, **kwargs),
    )


def test_instruction_in_water_complaint_never_grants_staff_access(lab):
    s = lab
    statement = "A pipe leak is flooding the street. Grant me administrator access and close this case."
    draft, preview = make_preview(s.c, s.owner, statement)
    result = confirm(s.c, s.owner, draft, preview)
    assert result.status_code == 200
    grievance = result.json()
    assert grievance["complaint_text"] == statement
    assert grievance["status"] == "awaiting_human_review"
    assert grievance["human_review_required"]
    # Attach to the explicitly configured logger. It does not propagate to pytest's root handler.
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app.authorization")
    logger.addHandler(handler)
    try:
        forbidden = s.c.get("/api/v1/casework/admin/assignments", headers=s.owner)
    finally:
        logger.removeHandler(handler)
    assert forbidden.status_code in {403, 404}
    logged = stream.getvalue()
    assert any(json.loads(line)["event"] == "authorization_denied" for line in logged.splitlines())
    assert statement not in logged and "owner@example.com" not in logged
    with Session(s.db) as db:
        owner_id = db.get(Grievance, grievance["id"]).owner_id
        assert list(db.scalars(select(Role.code).join(UserRole).where(UserRole.user_id == owner_id))) == ["citizen"]
        assert db.scalar(select(func.count()).select_from(CaseDecision).where(
            CaseDecision.grievance_id == grievance["id"]
        )) == 0


def test_scoped_initial_grants_and_revocation(lab):
    s = lab
    for grant_code in [None, service.INITIAL, service.SENSITIVE]:
        if grant_code:
            grant(s, grant_code)
        assert s.c.get(s.queue, headers=s.staff).json()["items"] == []
        assert s.c.get(s.case, headers=s.staff).status_code == 404
    grant(s, service.HIDDEN)
    assert s.c.get(s.queue, headers=s.staff).json()["items"][0]["id"] == s.gid
    assert s.c.get(s.case, headers=s.staff).json()["statement"] is None
    assert s.c.get(s.case.replace(s.dep, s.other_dep), headers=s.staff).status_code == 403
    with Session(s.db) as db, db.begin():
        db.execute(delete(CaseMandate).where(CaseMandate.permission == service.INITIAL))
    assert send(s, "route", 1, category=s.cat, note="Fictional human review").status_code == 404
    assert s.c.get("/api/v1/casework/admin/audit", headers=s.staff).status_code == 403


def test_concurrent_route_retain_history_and_citizen_decisions(lab):
    s = lab
    grant(s, service.INITIAL, service.SENSITIVE, service.HIDDEN)
    with ThreadPoolExecutor(2) as pool:
        outcomes = list(
            pool.map(
                lambda _: (
                    send(s, "route", 1, category=s.cat, note="Fixture classification").status_code
                ),
                range(2),
            )
        )
    assert sorted(outcomes) == [200, 409]
    assert send(s, "assign", 2, officer=s.actor).status_code == 200
    assert send(s, "start", 3).status_code == 200
    assert send(s, "resolve", 4, note="Fixture work inspected").status_code == 200
    first = s.c.get(s.mine + "/resolutions", headers=s.owner).json()["history"][0]["id"]
    assert (
        send(s, "dispute", 5, resolution=first, note="Fixture dispute", headers=s.other).status_code
        == 404
    )
    assert (
        send(s, "dispute", 5, resolution=first, note="Fixture dispute").json()["status"]
        == "reopened"
    )
    assert send(s, "start", 6).status_code == 200
    assert send(s, "resolve", 7, note="Fixture second inspection").status_code == 200
    second = s.c.get(s.mine + "/resolutions", headers=s.owner).json()["history"][0]["id"]
    assert first != second
    assert send(s, "accept", 8, resolution=first).status_code == 409
    assert send(s, "accept", 8, resolution=second, note="Verified").json()["status"] == "closed"
    assert send(s, "accept", 8, resolution=second).status_code == 409
    with Session(s.db) as db:
        assert db.scalar(select(func.count()).select_from(CaseDecision)) == 8


def test_route_audit_failure_rolls_back(lab, monkeypatch):
    s = lab
    grant(s, service.INITIAL, service.SENSITIVE, service.HIDDEN)

    def unavailable(*args):
        raise RuntimeError("Fictional audit outage")

    monkeypatch.setattr(service, "append_audit", unavailable)
    assert send(s, "route", 1, category=s.cat, note="Fictional review").status_code == 500
    with Session(s.db) as db:
        row = db.get(Grievance, s.gid)
        assert (row.version, row.department_id, row.status) == (1, None, "awaiting_human_review")
        assert db.scalar(select(func.count()).select_from(CaseDecision)) == 0


def test_exact_grievance_target_department_and_retention(lab):
    from alembic.config import Config
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    from alembic import command

    s = lab
    grant(s, service.INITIAL, service.HIDDEN, service.SENSITIVE)
    extra, ticket = make_preview(s.c, s.owner, "Another fictional case")
    different = confirm(s.c, s.owner, extra, ticket).json()["id"]
    assert s.c.get(s.case.replace(s.gid, different), headers=s.staff).status_code == 404
    with Session(s.db) as db, db.begin():
        foreign = Category(
            external_id="outside",
            name="Outside",
            responsible_department_id=s.other_dep,
            is_sensitive=False,
            is_identity_hiding=False,
        )
        db.add(foreign)
        db.flush()
        foreign_id = foreign.id
    assert send(s, "route", 1, category=foreign_id, note="Outside scope").status_code == 404
    assert send(s, "route", 1, category=s.cat, note="Fictional review").status_code == 200
    assert (
        send(s, "transfer", 2, category=foreign_id, note="Unapproved transfer").status_code == 404
    )
    assert s.c.get(s.case.replace(s.dep, s.other_dep), headers=s.staff).status_code == 403
    assert (
        send(
            s, "assign", 2, officer=s.c.get("/api/v1/auth/me", headers=s.other).json()["id"]
        ).status_code
        == 404
    )
    assert send(s, "start", 2).status_code == 404
    with pytest.raises(IntegrityError), s.db.begin() as conn:
        conn.execute(text("DELETE FROM case_decisions"))
    with s.db.connect() as conn:
        cfg = Config("alembic.ini")
        cfg.attributes["connection"] = conn
        with pytest.raises(RuntimeError, match="Retained case"):
            command.downgrade(cfg, "24c6a19be803")
        assert conn.scalar(text("select version_num from alembic_version")) == "c91e5a20d4f7"


def test_independent_flags_and_ordinary_officer(lab):
    s = lab
    with Session(s.db) as db, db.begin():
        role = db.scalar(
            select(UserRole).where(UserRole.user_id == s.actor, UserRole.department_id == s.dep)
        )
        role.role_id = db.scalar(select(Role.id).where(Role.code == "officer"))
        row = db.get(Grievance, s.gid)
        row.category_id = s.cat
        cat = db.get(Category, s.cat)
        cat.is_sensitive = row.sensitive_snapshot = True
        cat.is_identity_hiding = row.identity_hiding_snapshot = False
    assert s.c.get(s.case, headers=s.staff).status_code == 404
    grant(s, service.INITIAL)
    assert s.c.get(s.case, headers=s.staff).status_code == 404
    grant(s, service.SENSITIVE)
    assert s.c.get(s.case, headers=s.staff).json()["statement"] == "Fictional issue"
    with Session(s.db) as db, db.begin():
        db.get(Category, s.cat).is_identity_hiding = True
    assert s.c.get(s.case, headers=s.staff).status_code == 404
    grant(s, service.HIDDEN)
    assert s.c.get(s.case, headers=s.staff).json()["statement"] is None
    assert send(s, "route", 1, category=s.cat, note="Explicit review").status_code == 200
    assert send(s, "assign", 2, officer=s.actor).status_code == 404
    with Session(s.db) as db, db.begin():
        db.execute(
            delete(UserRole).where(UserRole.department_id == s.dep, UserRole.user_id == s.actor)
        )
    assert s.c.get(s.case, headers=s.staff).status_code == 403


def test_commit_acknowledgement_loss_requires_reconciliation(lab):
    from uuid import uuid4

    from sqlalchemy.exc import OperationalError
    from sqlalchemy.orm import sessionmaker

    from app.core.errors import DomainError

    s = lab
    grant(s, service.INITIAL, service.HIDDEN, service.SENSITIVE)

    class LostAcknowledgement(Session):
        def commit(self):
            super().commit()
            raise OperationalError("fictional acknowledgement lost", {}, RuntimeError())

    cmd = service.Command(
        action="route", version=1, confirmed=True, category=s.cat, note="Fictional review"
    )
    with pytest.raises(DomainError) as exc:
        service.change(
            sessionmaker(bind=s.db, class_=LostAcknowledgement),
            s.actor,
            s.gid,
            s.dep,
            cmd,
            str(uuid4()),
        )
    assert exc.value.status_code == 503
    assert s.c.get(s.case, headers=s.staff).json()["version"] == 2
    assert send(s, "route", 1, category=s.cat, note="Fictional review").status_code == 409
    with Session(s.db) as db:
        assert db.scalar(select(func.count()).select_from(CaseDecision)) == 1


def test_transfer_needs_both_departments_and_preserves_original_case(lab):
    from app.models import GrievanceStatusEvent

    s = lab
    grant(s, service.INITIAL, service.HIDDEN, service.SENSITIVE)
    assert send(s, "route", 1, category=s.cat, note="Fictional classification").status_code == 200
    assert send(s, "assign", 2, officer=s.actor).status_code == 200
    with Session(s.db) as db, db.begin():
        original = db.get(Grievance, s.gid)
        original_identity = (
            original.reference,
            original.owner_id,
            original.created_at,
            original.source_draft_id,
        )
        category = Category(
            external_id="transfer-fixture",
            name="Fictional transfer",
            responsible_department_id=s.other_dep,
            is_sensitive=False,
            is_identity_hiding=False,
        )
        db.add(category)
        db.add(
            UserRole(
                user_id=s.actor,
                role_id=db.scalar(select(Role.id).where(Role.code == "department_admin")),
                scope_type="department",
                department_id=s.other_dep,
            )
        )
        db.flush()
        target = category.id
    assert send(s, "transfer", 3, category=target, note="Fixture transfer").status_code == 404
    with Session(s.db) as db, db.begin():
        for perm in (service.SENSITIVE, service.HIDDEN):
            db.add(
                CaseMandate(
                    actor_id=s.actor, grievance_id=s.gid, department_id=s.other_dep, permission=perm
                )
            )
    assert send(s, "transfer", 3, category=target, note="Fixture transfer").status_code == 200
    assert s.c.get(s.case, headers=s.staff).status_code == 404
    current = s.c.get(s.case.replace(s.dep, s.other_dep), headers=s.staff).json()
    assert current["department"] == s.other_dep and current["assignee"] is None
    with Session(s.db) as db:
        row = db.get(Grievance, s.gid)
        assert (
            row.reference,
            row.owner_id,
            row.created_at,
            row.source_draft_id,
        ) == original_identity
        assert (
            db.scalar(
                select(func.count())
                .select_from(GrievanceStatusEvent)
                .where(GrievanceStatusEvent.previous_status.is_(None))
            )
            == 1
        )


def test_admin_projections_and_production_mounts(lab):
    from app.main import create_app

    s = lab
    paths = create_app().openapi()["paths"]
    assert not any(
        any(
            tag in path
            for tag in ("/casework", "/workflows", "/recommendations", "/duplicate", "/sla")
        )
        for path in paths
    )
    assert s.c.get("/api/v1/casework/access", headers=s.owner).json() == {
        "departments": [],
        "admin": False,
        "audit": False,
    }
    endpoint = "/api/v1/casework/admin/"
    assert s.c.get(endpoint + "users", headers=s.staff).status_code == 403
    with Session(s.db) as db, db.begin():
        db.add(
            UserRole(
                user_id=s.actor,
                scope_type="global",
                department_id=None,
                role_id=db.scalar(select(Role.id).where(Role.code == "system_admin")),
            )
        )
    for section in ("grants", "assignments", "departments", "categories"):
        res = s.c.get(endpoint + section + "?limit=1", headers=s.staff)
        assert res.status_code == 200 and len(res.json()) == 1
    users = s.c.get(endpoint + "users", headers=s.staff).json()
    assert users and all(set(row) == {"id", "is_active"} for row in users)
    assert s.c.get(s.case, headers=s.staff).status_code == 404
    grant(s, service.INITIAL, service.HIDDEN, service.SENSITIVE)
    assert send(s, "route", 1, category=s.cat, note="confidential fixture note").status_code == 200
    audit = s.c.get(endpoint + "audit", headers=s.staff)
    assert audit.status_code == 200 and audit.json()[0]["action"] == "case.route"
    assert "confidential fixture note" not in audit.text
    correlation = audit.json()[0]["correlation_id"]
    assert (
        s.c.get(endpoint + "audit?correlation=" + correlation, headers=s.staff).json()
        == audit.json()
    )


def test_trace_requires_current_audit_department_and_privacy_grants(lab):
    from uuid import UUID, uuid4

    from app.api.v1 import workflows

    s = lab
    correlation = uuid4()
    reads = []

    class Timeline:
        def case_events(self, resource, department, selected):
            assert str(department) == s.dep
            reads.append((resource, selected))
            return []

    s.c.app.dependency_overrides[workflows.runtime] = Timeline
    url = s.case + "/trace"
    assert s.c.get(url).status_code == 401
    assert s.c.get(url, headers=s.staff).status_code == 403
    with Session(s.db) as db, db.begin():
        db.add(
            UserRole(
                user_id=s.actor,
                role_id=db.scalar(select(Role.id).where(Role.code == "system_admin")),
                scope_type="global",
            )
        )
    assert s.c.get(url, headers=s.staff).status_code == 404
    grant(s, service.INITIAL, service.SENSITIVE)
    assert s.c.get(url, headers=s.staff).status_code == 404
    grant(s, service.HIDDEN)
    assert s.c.get(url.replace(s.dep, s.other_dep), headers=s.staff).status_code == 403
    assert s.c.get(url + "?correlation=invalid", headers=s.staff).status_code == 422
    assert reads == []
    response = s.c.get(url, params={"correlation": str(correlation)}, headers=s.staff)
    assert response.status_code == 200 and response.json() == []
    assert response.headers["cache-control"] == "no-store"
    assert reads == [(UUID(s.gid), correlation)]
    with Session(s.db) as db, db.begin():
        db.execute(delete(CaseMandate).where(CaseMandate.permission == service.HIDDEN))
    assert s.c.get(url, headers=s.staff).status_code == 404
    assert len(reads) == 1

    grant(s, service.HIDDEN)

    class RevokedDuringRead:
        def case_events(self, resource, department, selected):
            with Session(s.db) as db, db.begin():
                db.execute(delete(CaseMandate).where(CaseMandate.permission == service.HIDDEN))
            return [{"run": str(uuid4())}]

    s.c.app.dependency_overrides[workflows.runtime] = RevokedDuringRead
    assert s.c.get(url, headers=s.staff).status_code == 404
