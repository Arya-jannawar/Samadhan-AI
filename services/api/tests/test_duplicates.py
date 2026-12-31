"""Isolated live fictional grievances and version-bound fictional vectors. No historical corpus."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker
from test_authorization import make_user

from alembic import command
from app.api.v1 import duplicates
from app.api.v1.auth import auth_settings
from app.core.errors import DomainError
from app.core.tokens import create_access_token
from app.models import (
    AuditEvent,
    Category,
    Department,
    Grievance,
    GrievanceDraft,
    GrievanceStatusEvent,
)
from app.models.duplicates import (
    DuplicateDecision,
    DuplicateGroup,
    DuplicateMandate,
    DuplicateMember,
    DuplicatePair,
)
from app.schemas.duplicates import Detection, RankingPolicy
from app.services.duplicate_similarity import (
    AdapterUnavailable,
    approved_unit,
    compare,
)
from app.services.duplicates import DuplicateService


class FictionalVectors:
    def __init__(self):
        self.values = {}

    def vector(self, grievance_id, version):
        return self.values.get((grievance_id, version))


@pytest.fixture
def case(auth_context):
    client, engine = auth_context
    sessions = sessionmaker(engine, expire_on_commit=False)
    vectors = FictionalVectors()
    with sessions() as db:
        dep = Department(name="Fixture A", external_id="A")
        other = Department(name="Fixture B", external_id="B")
        db.add_all([dep, other])
        db.flush()
        staff = make_user(db, ("officer", dep.id))
        outsider = make_user(db, ("officer", other.id))
        owner = make_user(db, ("citizen", None))
        cat = Category(
            name="Fixture issue",
            external_id="C",
            responsible_department_id=dep.id,
            is_sensitive=False,
            is_identity_hiding=False,
        )
        db.add(cat)
        db.flush()
        rows = []
        for language in ("en", "hi", "mr"):
            d = GrievanceDraft(
                owner_id=owner.id,
                confirmed_by_id=owner.id,
                state="confirmed",
                confirmed_at=datetime.now(UTC),
                language=language,
                complaint_text="Fictional private body",
            )
            db.add(d)
            db.flush()
            g = Grievance(
                reference=str(uuid4()),
                owner_id=owner.id,
                source_draft_id=d.id,
                department_id=dep.id,
                category_id=cat.id,
                status="routed",
                language=language,
                complaint_text=d.complaint_text,
                locality="Ward A",
                taluka="Taluka A",
                human_review_required=False,
                identity_hiding_snapshot=False,
                sensitive_snapshot=False,
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
            db.add(g)
            db.flush()
            rows.append(g)
            vectors.values[g.id, 1] = (1.0, 0.0)
        db.commit()
    service = DuplicateService(sessions, vectors)
    config = client.app.dependency_overrides[auth_settings]()
    headers = {"Authorization": "Bearer " + create_access_token(staff.id, config)}
    outsider_headers = {"Authorization": "Bearer " + create_access_token(outsider.id, config)}
    path = "/api/v1/grievances/" + rows[0].id + "/duplicate-candidates"
    assert client.get(path, headers=headers).status_code in (200, 404, 503)
    if not any(getattr(r, "path", "").endswith("/duplicate-candidates") for r in client.app.routes):
        client.app.include_router(duplicates.router, prefix="/api/v1")
    client.app.dependency_overrides[duplicates.duplicate_service] = lambda: service
    return SimpleNamespace(**locals())


def grant(c):
    with c.sessions.begin() as db:
        db.add(DuplicateMandate(actor_id=c.staff.id, department_id=c.dep.id))


def detect(c):
    return c.service.detect(c.staff.id, c.rows[0].id, Detection(), uuid4())


def test_scoped_http_review_group_and_withdrawal(case):
    c = case
    assert c.client.post(c.path, json={}).status_code == 401
    assert c.client.post(c.path, json={}, headers=c.outsider_headers).status_code == 404
    result = c.client.post(c.path, json={"top_k": 1}, headers=c.headers)
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    candidate = result.json()["candidates"][0]
    assert "Fictional private body" not in result.text and "Ward A" not in result.text
    assert candidate["other_grievance_id"] == min(r.id for r in c.rows[1:])
    assert c.client.get(c.path, headers=c.headers).json()["candidates"] == [candidate]
    assert c.client.post(c.path, json={"top_k": 1}, headers=c.headers).json()["candidates"] == [
        candidate
    ]
    pid = candidate["pair_id"]
    review = "/api/v1/duplicate-pairs/" + pid + "/review"
    group = "/api/v1/duplicate-groups/" + pid
    decision = {"decision": "accept", "reason": "same_incident", "version": 1}
    assert c.client.post(review, json=decision, headers=c.headers).status_code == 403
    grant(c)
    assert c.client.post(review, json=decision, headers=c.outsider_headers).status_code == 404
    accepted = c.client.post(review, json=decision, headers=c.headers)
    assert accepted.status_code == 200 and accepted.json()["version"] == 2
    assert c.client.post(review, json=decision, headers=c.headers).status_code == 409
    assert set(c.client.get(group, headers=c.headers).json()["members"]) == {
        c.rows[0].id,
        candidate["other_grievance_id"],
    }
    assert c.client.get(group, headers=c.outsider_headers).status_code == 404
    assert (
        c.client.post(
            group + "/withdraw", json={"version": 2, "reason": "incorrect_link"}, headers=c.headers
        ).status_code
        == 200
    )
    assert c.client.get(group, headers=c.headers).status_code == 404
    with c.sessions() as db:
        reviews = list(
            db.scalars(select(DuplicateDecision).order_by(DuplicateDecision.pair_version))
        )
        assert [r.decision for r in reviews] == ["accepted", "withdrawn"]
        for r in reviews:
            event = db.get(AuditEvent, r.audit_id)
            assert event.actor_id == c.staff.id and event.correlation_id
        assert [
            (
                db.get(Grievance, r.id).reference,
                db.get(Grievance, r.id).owner_id,
                db.get(Grievance, r.id).status,
                db.get(Grievance, r.id).version,
            )
            for r in c.rows
        ] == [(r.reference, c.owner.id, "routed", 1) for r in c.rows]
        assert db.scalar(select(func.count()).select_from(GrievanceStatusEvent)) == 0


def test_current_eligibility_and_audit_failure(case, monkeypatch):
    c = case
    grant(c)
    pair = detect(c).candidates[0]
    pid = str(pair.pair_id)

    def accept():
        return c.service.decide(c.staff.id, pid, 1, "accept", "same_incident", uuid4())

    with c.sessions.begin() as db:
        db.get(Category, c.cat.id).is_sensitive = True
    with pytest.raises(DomainError) as exc:
        accept()
    assert exc.value.status_code == 404
    with c.sessions.begin() as db:
        db.get(Category, c.cat.id).is_sensitive = False
        db.get(Grievance, str(pair.other_grievance_id)).version = 2
    with pytest.raises(DomainError) as exc:
        accept()
    assert exc.value.status_code == 409
    with c.sessions.begin() as db:
        db.get(Grievance, str(pair.other_grievance_id)).version = 1
    with monkeypatch.context() as scoped:

        def fault(*args):
            raise RuntimeError("fictional audit failure")

        scoped.setattr("app.services.duplicates.append_audit", fault)
        with pytest.raises(DomainError) as exc:
            accept()
        assert exc.value.status_code == 503
    with c.sessions() as db:
        assert db.get(DuplicatePair, pid).state == "pending"
        assert db.scalar(select(func.count()).select_from(DuplicateDecision)) == 0
    with c.sessions.begin() as db:
        db.delete(db.get(DuplicateMandate, (c.staff.id, c.dep.id)))
    with pytest.raises(DomainError) as exc:
        accept()
    assert exc.value.status_code == 403


def test_concurrent_conflicting_decisions_and_retention(case):
    c = case
    grant(c)
    pid = str(detect(c).candidates[0].pair_id)

    def review(op):
        try:
            return c.service.decide(
                c.staff.id,
                pid,
                1,
                op,
                {"accept": "same_incident", "reject": "different_incident"}[op],
                uuid4(),
            ).state
        except DomainError as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(review, ["accept", "reject"]))
    assert 409 in outcomes and len(set(outcomes) & {"accepted", "rejected"}) == 1
    with c.engine.connect() as conn:
        cfg = Config("alembic.ini")
        cfg.attributes["connection"] = conn
        with pytest.raises(RuntimeError, match="Retained duplicate"):
            command.downgrade(cfg, "0d74c4a21f88")
        assert conn.scalar(text("select version_num from alembic_version")) == "174bb971a05d"
        assert conn.scalar(select(func.count()).select_from(DuplicateDecision)) == 1


def test_independent_filters_and_empty_results(case):
    c = case
    with c.sessions.begin() as db:
        db.get(Grievance, c.rows[1].id).human_review_required = True
        db.get(Grievance, c.rows[2].id).created_at -= timedelta(days=8)
    assert detect(c).candidates == ()
    with c.sessions.begin() as db:
        db.get(Category, c.cat.id).is_identity_hiding = None
    with pytest.raises(DomainError) as exc:
        detect(c)
    assert exc.value.status_code == 404


def test_adapter_failure_missing_projection_and_timestamp(case):
    c = case
    c.vectors.values[c.rows[0].id, 1] = (float("nan"),)
    assert detect(c).status == "unavailable"
    c.vectors.values.clear()
    assert detect(c).status == "insufficient_information"
    with c.sessions.begin() as db:
        db.get(Grievance, c.rows[0].id).created_at = None
    assert detect(c).status == "insufficient_information"
    with c.sessions() as db:
        assert db.scalar(select(func.count()).select_from(DuplicatePair)) == 0


def test_rejection_is_retained_and_not_resuggested(case):
    c = case
    grant(c)
    pair = detect(c).candidates[0]
    r = c.service.decide(c.staff.id, str(pair.pair_id), 1, "reject", "different_incident", uuid4())
    assert r.state == "rejected" and pair.pair_id not in {p.pair_id for p in detect(c).candidates}


def test_no_transitive_group_and_late_withdrawal(case):
    c = case
    grant(c)
    a, b, d = (r.id for r in c.rows)

    def accept_link(source, target):
        result = c.service.detect(c.staff.id, source, Detection(), uuid4())
        pair = next(p for p in result.candidates if str(p.other_grievance_id) == target)
        return c.service.decide(
            c.staff.id, str(pair.pair_id), pair.version, "accept", "same_incident", uuid4()
        )

    ab = accept_link(a, b)
    bd = accept_link(b, d)
    assert set(map(str, ab.members)) == {a, b} and set(map(str, bd.members)) == {b, d}
    with c.sessions.begin() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(DuplicatePair)
                .where(DuplicatePair.state == "accepted")
            )
            == 2
        )
        changed = db.get(Grievance, b)
        changed.version += 1
        changed.status = "resolved"
    result = c.service.decide(
        c.staff.id, str(ab.pair_id), ab.version, "withdraw", "new_information", uuid4()
    )
    assert result.state == "withdrawn"


def test_projection_loss_and_partial_failure(case, monkeypatch):
    c = case
    grant(c)
    original = c.vectors.vector

    def failing(gid, version):
        if gid == c.rows[2].id:
            raise RuntimeError("private input")
        return original(gid, version)

    with monkeypatch.context() as m:
        m.setattr(c.vectors, "vector", failing)
        result = detect(c)
        assert result.status == "unavailable" and not result.candidates
    with c.sessions() as db:
        assert not db.scalar(select(DuplicatePair.id).limit(1))
    pair = detect(c).candidates[0]
    del c.vectors.values[str(pair.other_grievance_id), 1]
    assert pair.pair_id not in {
        p.pair_id for p in c.service.candidates(c.staff.id, c.rows[0].id, 10, 0).candidates
    }
    with pytest.raises(DomainError) as exc:
        c.service.decide(c.staff.id, str(pair.pair_id), 1, "accept", "same_incident", uuid4())
    assert exc.value.status_code == 409


def test_purpose_bound_local_projection():
    from app.rag.embeddings import E5Embedder
    from app.rag.preprocessing import content_digest
    from app.services.duplicate_similarity import DuplicateProjection, LocalProjectionVectors

    gid = uuid4()
    projection = DuplicateProjection(
        purpose="duplicate_detection",
        grievance_id=gid,
        grievance_version=1,
        policy_version="fictional-v1",
        sanitized_text="Fictional approved label",
        sanitized_digest=content_digest("Fictional approved label"),
        status="approved",
    )
    calls = []

    class FictionalLocal(E5Embedder):
        @property
        def verified_local(self):
            return True

        def embed_passages(self, texts):
            calls.append(texts)
            return ((1.0, 0.0),)

    encoder = FictionalLocal(lambda texts: [])
    adapter = LocalProjectionVectors(lambda _: projection, encoder)
    assert adapter.vector(str(gid), 1) == (1.0, 0.0)
    assert adapter.vector(str(uuid4()), 1) is None and adapter.vector(str(gid), 2) is None
    assert calls == [("Fictional approved label",)]
    with pytest.raises(AdapterUnavailable):
        LocalProjectionVectors(lambda _: projection, E5Embedder(lambda texts: [])).vector(
            str(gid), 1
        )


def test_query_bounds_privacy_and_role_loss(case):
    from app.models import User

    c = case
    for payload in ({"top_k": 21}, {"department_id": c.dep.id}, {"owner_id": c.owner.id}):
        assert c.client.post(c.path, json=payload, headers=c.headers).status_code == 422
    grant(c)
    pair = detect(c).candidates[0]
    pid = str(pair.pair_id)
    with c.sessions.begin() as db:
        db.get(Grievance, str(pair.other_grievance_id)).human_review_required = True
    assert pair.pair_id not in {
        p.pair_id for p in c.service.candidates(c.staff.id, c.rows[0].id, 10, 0).candidates
    }
    with pytest.raises(DomainError) as exc:
        c.service.decide(c.staff.id, pid, 1, "accept", "same_incident", uuid4())
    assert exc.value.status_code == 404
    with c.sessions.begin() as db:
        db.get(User, c.staff.id).is_active = False
    assert c.client.get(c.path, headers=c.headers).status_code == 401


def test_database_rejects_self_links_and_reversed_or_repeated_members(case):
    from sqlalchemy.exc import IntegrityError

    c = case
    pair = detect(c).candidates[0]
    a, b = sorted((c.rows[0].id, str(pair.other_grievance_id)))
    for first, second in [(a, a), (b, a), (a, b)]:
        with pytest.raises(IntegrityError), c.sessions.begin() as db:
            db.add(
                DuplicatePair(
                    first_id=first,
                    second_id=second,
                    first_version=1,
                    second_version=1,
                    department_id=c.dep.id,
                    assessment=pair.similarity.model_dump(mode="json"),
                )
            )


def test_ranking_requires_corroboration():
    base = dict(
        id=str(uuid4()),
        version=1,
        created_at=datetime.now(UTC),
        category_id="A",
        taluka="T",
        locality="L",
    )
    a = SimpleNamespace(**base)

    def score(vector=(1.0, 0.0), **changes):
        return compare(a, SimpleNamespace(**(base | changes)), (1.0, 0.0), vector, RankingPolicy())

    assert score().score == 1
    assert score(locality="Other").score < score().score
    assert score(locality=None, taluka=None) is None
    assert score(taluka="B") is None
    assert score(category_id="B") is None
    assert score(vector=(0.0, 1.0)) is None
    assert score(created_at=a.created_at + timedelta(days=8)) is None
    for bad in [(float("inf"),), (0.0,), (True,), ("no",), ()]:
        adapter = FictionalVectors()
        adapter.values[a.id, 1] = bad
        with pytest.raises(AdapterUnavailable):
            approved_unit(adapter, a)


def test_explicit_complete_roster_group(case, monkeypatch):
    c = case
    grant(c)
    ids = sorted(r.id for r in c.rows)
    body = {
        "members": [{"grievance_id": gid, "version": 1} for gid in ids],
        "reason": "same_incident",
    }
    route = "/api/v1/duplicate-groups"

    def accept(a, b):
        p = next(
            p
            for p in c.service.detect(c.staff.id, a, Detection(), uuid4()).candidates
            if str(p.other_grievance_id) == b
        )
        return c.service.decide(
            c.staff.id, str(p.pair_id), p.version, "accept", "same_incident", uuid4()
        )

    ab = accept(ids[0], ids[1])
    accept(ids[1], ids[2])
    assert c.client.post(route, json=body, headers=c.headers).status_code == 409
    assert c.client.post(route, json=body, headers=c.outsider_headers).status_code == 404
    bad = dict(body, members=[body["members"][0]] * 3)
    assert c.client.post(route, json=bad, headers=c.headers).status_code == 422
    accept(ids[0], ids[2])
    with c.sessions() as db:
        assert not db.scalar(select(DuplicateGroup.id))
    with monkeypatch.context() as m:

        def fault(*args):
            raise RuntimeError("fictional audit refusal")

        m.setattr("app.services.duplicates.append_audit", fault)
        assert c.client.post(route, json=body, headers=c.headers).status_code == 503
    with c.sessions() as db:
        assert not db.scalar(select(DuplicateGroup.id))
        assert not db.scalar(select(DuplicateMember.group_id))
    response = c.client.post(route, json=body, headers=c.headers)
    assert response.status_code == 200, response.text
    group = response.json()
    assert group["members"] == body["members"]
    assert (
        c.client.post(
            route, json=dict(body, members=body["members"][::-1]), headers=c.headers
        ).json()
        == group
    )
    path = route + "/" + group["group_id"]
    assert c.client.get(path, headers=c.headers).json() == group
    assert c.client.get(path, headers=c.outsider_headers).status_code == 404
    c.service.decide(c.staff.id, str(ab.pair_id), ab.version, "withdraw", "incorrect_link", uuid4())
    assert c.client.get(path, headers=c.headers).status_code == 404
    withdrawal = {"version": 1, "reason": "incorrect_link"}
    assert (
        c.client.post(path + "/withdraw", json=withdrawal, headers=c.outsider_headers).status_code
        == 404
    )
    removed = c.client.post(path + "/withdraw", json=withdrawal, headers=c.headers)
    assert removed.status_code == 200 and removed.json()["state"] == "withdrawn"
    assert c.client.post(path + "/withdraw", json=withdrawal, headers=c.headers).status_code == 409
    with c.sessions() as db:
        assert db.scalar(select(func.count()).select_from(DuplicateMember)) == 3
        saved = db.get(DuplicateGroup, group["group_id"])
        assert db.get(AuditEvent, saved.audit_id).actor_id == c.staff.id
