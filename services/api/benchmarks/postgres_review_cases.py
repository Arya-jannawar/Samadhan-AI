"""Explicit pytest lane. Each invocation requires a separately restored empty fictional lab."""

import base64
import os
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
from types import SimpleNamespace
from uuid import uuid4

import pytest
from services.api.benchmarks.postgres_lab import HEAD, ROOT, lab_engine, target
from sqlalchemy import event, select, text
from test_authenticated_history import prepare_release
from test_authenticated_history import reviewed_case as reviewed_case

from app.api.v1.auth import auth_settings
from app.core.config import Settings
from app.core.errors import DomainError
from app.models import Department, ImportRun, ReleaseDomain, ReleaseReceipt, Role, User
from app.rag.finalization import finalize
from app.rag.generation_authority import record_generation
from app.rag.indexer import rebuild
from app.rag.integrated import ApprovedQueryProjection
from app.rag.preprocessing import content_digest
from app.rag.release_authority import lock_expected_domain, publish_projection
from app.rag.reviewer import set_mandate
from app.services.release_writers import (
    reassign_for_review,
    set_account_active,
    set_category_privacy,
    set_role_assignment,
)


@pytest.fixture
def auth_context():
    identity = os.environ["SAMADHAN_TEST_LAB_ID"]
    engine = lab_engine(*target(ROOT, identity), getpass("Dedicated lab password: "))
    with engine.connect() as c:
        if (
            c.scalar(text("SELECT version_num FROM public.alembic_version")) != HEAD
            or any(c.scalar(select(m.id).limit(1)) for m in (User, ImportRun, ReleaseReceipt))
            or c.scalar(select(ReleaseDomain.id).where(ReleaseDomain.status != "disabled").limit(1))
        ):
            raise ValueError("Fresh migrated lab required for each scenario")
    config = Settings(
        _env_file=None,
        auth_enabled=True,
        jwt_secret=base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
    )
    yield (
        SimpleNamespace(app=SimpleNamespace(dependency_overrides={auth_settings: lambda: config})),
        engine,
    )
    engine.dispose()


def test_real_release_order(reviewed_case):
    c = reviewed_case
    scenario = os.environ["SAMADHAN_TEST_SCENARIO"]
    order = os.environ["SAMADHAN_TEST_ORDER"]
    assert order in ("decision-first", "writer-first")
    backend, req, doc, att = prepare_release(c)
    if scenario == "reassignment":
        with c.sessions.begin() as db:
            other = Department(external_id="fictional-transfer", name="Fictional transfer")
            db.add(other)
            db.flush()
            transfer_id = other.id
    if scenario == "attestation":
        action = c.intent("withdraw").model_copy(update={"attestation_id": att})
    else:
        action = c.intent("revoke")

    def writer():
        if scenario in ("approval", "attestation"):
            c.service.decide(c.tokens[1 if scenario == "attestation" else 0], action, uuid4())
        else:
            with c.sessions.begin() as db:
                if scenario == "privacy":
                    set_category_privacy(
                        db, c.history.category_id, sensitive=False, identity_hiding=True
                    )
                elif scenario == "account":
                    set_account_active(db, c.people[0].id, False)
                elif scenario == "role":
                    role = db.scalar(select(Role).where(Role.code == "officer"))
                    set_role_assignment(db, c.people[0].id, role.id, c.dep, granted=False)
                elif scenario == "reassignment":
                    reassign_for_review(db, c.grievance.id, 1, transfer_id, c.history.category_id)
                elif scenario == "generation":
                    domain = lock_expected_domain(db, c.spec.dataset, c.domain().epoch)
                    assert domain.dataset == "fictional_fixture" and domain.status == "enabled"
                    domain.status = "disabled"
                    domain.epoch += 1
                    db.flush()
                    old = backend.store.current()
                    with c.sessions() as staging:
                        new = rebuild(
                            staging,
                            c.spec,
                            backend.authority,
                            c.encoder,
                            backend.store,
                            previous=old,
                        )
                    record_generation(
                        db,
                        backend.store,
                        backend.authority,
                        c.spec,
                        new,
                        expected_epoch=domain.epoch,
                        previous_id=str(old.id),
                    )
                elif scenario == "projection":
                    value = "Fictional replacement projection"
                    projection = ApprovedQueryProjection(
                        grievance_id=req.grievance,
                        grievance_version=1,
                        policy_version=c.spec.policy_version,
                        sanitized_text=value,
                        sanitized_digest=content_digest(value),
                        status="approved",
                    )
                    publish_projection(db, c.spec.dataset, c.domain().epoch, projection)
                elif scenario == "reviewer-mandate":
                    set_mandate(db, c.people[0].id, c.dep, c.spec.dataset, "revoke", granted=False)
                else:
                    raise ValueError("Unsupported writer scenario")

    def decision():
        try:
            if scenario == "reviewer-mandate":
                c.service.decide(c.tokens[0], action, uuid4())
                return True
            return bool(finalize(c.sessions, backend, req, 1).supporting_ids)
        except (DomainError, ValueError):
            return False

    # Hold the leader after its first coordination lock. Wait for PostgreSQL itself to
    # report the second backend blocked by that PID before releasing the first.
    local = threading.local()
    leader_ready = threading.Event()
    release = threading.Event()
    pids = {}
    lock_table = (
        "actor_authorization_versions" if scenario in {"account", "role"} else "rag_release_domains"
    )

    def after(conn, cursor, statement, *args):
        if (
            getattr(local, "worker", None) == "leader"
            and not leader_ready.is_set()
            and lock_table in statement
            and "FOR " in statement.upper()
        ):
            pids["leader"] = conn.connection.driver_connection.info.backend_pid
            leader_ready.set()
            if not release.wait(20):
                raise TimeoutError("Writer did not contend")

    def before(conn, cursor, statement, *args):
        if (
            getattr(local, "worker", None) == "follower"
            and lock_table in statement
            and "FOR " in statement.upper()
        ):
            pids["follower"] = conn.connection.driver_connection.info.backend_pid

    def invoke(label, fn):
        local.worker = label
        return fn()

    event.listen(c.engine, "after_cursor_execute", after)
    event.listen(c.engine, "before_cursor_execute", before)
    try:
        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = (decision, writer) if order == "decision-first" else (writer, decision)
            a = workers.submit(invoke, "leader", first)
            assert leader_ready.wait(15)
            b = workers.submit(invoke, "follower", second)
            try:
                with c.engine.connect() as observer:
                    end = time.monotonic() + 15
                    while time.monotonic() < end:
                        pid = pids.get("follower")
                        if pid and observer.scalar(
                            text("SELECT :leader = ANY(pg_blocking_pids(:pid))"),
                            {"leader": pids["leader"], "pid": pid},
                        ):
                            break
                        time.sleep(0.05)
                    else:
                        raise AssertionError("No database-observed coordination conflict")
            finally:
                release.set()
            result = (a.result(), b.result())
            assert result[0 if order == "decision-first" else 1] == (order == "decision-first")
    finally:
        release.set()
        event.remove(c.engine, "after_cursor_execute", after)
        event.remove(c.engine, "before_cursor_execute", before)
