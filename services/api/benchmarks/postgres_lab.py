"""Owner-run PostgreSQL acceptance lanes. No connection occurs on import or offline rendering."""

import argparse
import ctypes
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

from alembic.config import Config
from sqlalchemy import URL, create_engine, event, inspect, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

from alembic import command
from app.rag.storage_paths import safe_path

ROOT = Path(r"D:\Samadhan-PG-Lab")
DBNAME = "samadhan_phase4_lab"
PRIOR = "e91a62f347bc"
REVIEW_HEAD = "0d74c4a21f88"
DUPLICATE_HEAD = "174bb971a05d"
HEAD = "24c6a19be803"
REPO = Path(__file__).resolve().parents[3]


def target(root, confirmation):
    if os.name != "nt" or root != ROOT or ctypes.windll.kernel32.GetDriveTypeW("D:\\") != 3:
        raise ValueError("Dedicated fixed D drive required")
    marker = json.loads(
        safe_path(root / "lab-identity.json", regular_file=True).read_text(encoding="utf8")
    )
    nonce = str(UUID(confirmation))
    if (
        marker["id"] != nonce
        or marker["database"] != DBNAME
        or type(marker["port"]) is not int
        or not 49152 <= marker["port"] <= 65535
    ):
        raise ValueError("Lab identity mismatch")
    data = safe_path(root / nonce / "data")
    pid = safe_path(data / "postmaster.pid", regular_file=True).read_text().splitlines()
    if (
        len(pid) < 6
        or Path(pid[1]).resolve() != data
        or int(pid[3]) != marker["port"]
        or pid[5] != "127.0.0.1"
    ):
        raise ValueError("Unexpected local postmaster")
    return marker, data, int(pid[2])


def lab_engine(marker, data, started, password):
    if any(
        k.startswith("PG") or k in {"DATABASE_URL", "SAMADHAN_DATABASE_URL"} for k in os.environ
    ):
        raise ValueError("Inherited database configuration prohibited")
    engine = create_engine(
        URL.create(
            "postgresql+psycopg",
            username="samadhan_lab_operator",
            password=password,
            host="127.0.0.1",
            port=marker["port"],
            database=DBNAME,
        ),
        poolclass=NullPool,
        connect_args={"connect_timeout": 5},
    )

    @event.listens_for(engine, "do_connect")
    def local_identity(*args):
        if target(ROOT, marker["id"]) != (marker, data, started):
            raise ValueError("Local cluster identity changed")

    @event.listens_for(engine, "engine_connect")
    def live_identity(conn):
        row = conn.execute(
            text("""SELECT current_database(), session_user, inet_server_addr()::text,
            inet_server_port(),current_setting('data_directory'),current_setting('cluster_name'),
            system_identifier::text, extract(epoch from pg_postmaster_start_time())::bigint
            FROM pg_control_system()""")
        ).one()
        if (
            row[0] != DBNAME
            or row[1] != "samadhan_lab_operator"
            or row[2] != "127.0.0.1/32"
            and row[2] != "127.0.0.1"
            or row[3] != marker["port"]
            or Path(row[4]).resolve() != data
            or row[5] != marker["id"]
            or row[6] != str(marker["system_identifier"])
            or abs(row[7] - started) > 1
        ):
            raise ValueError("Live server identity mismatch")
        conn.rollback()

    return engine


def migrations(conn):
    cfg = Config(str(REPO / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO / "services/api/alembic"))
    cfg.attributes["connection"] = conn
    if inspect(conn).get_table_names(schema="public"):
        raise ValueError("Empty lab database required")
    conn.rollback()
    for rev in (PRIOR, REVIEW_HEAD, DUPLICATE_HEAD, HEAD):
        command.upgrade(cfg, rev)
        assert conn.scalar(text("SELECT version_num FROM alembic_version")) == rev
        conn.commit()
    command.check(cfg)
    conn.commit()
    command.downgrade(cfg, PRIOR)
    command.upgrade(cfg, HEAD)
    command.check(cfg)
    conn.commit()


def sqlstate(exc):
    return getattr(exc.orig, "sqlstate", None)


def contention(open_connection):
    """Two verified physical sessions. Both lock orders and actual server errors are observable."""
    table = "public.lab_probe_" + uuid4().hex
    with open_connection() as setup, setup.begin():
        setup.exec_driver_sql(f"CREATE TABLE {table}(id integer PRIMARY KEY, n integer NOT NULL)")
        setup.exec_driver_sql(f"INSERT INTO {table} VALUES (1,0),(2,0)")
    try:
        with open_connection() as a, open_connection() as b:
            assert a.scalar(text("SELECT pg_backend_pid()")) != b.scalar(
                text("SELECT pg_backend_pid()")
            )
            a.exec_driver_sql(f"SELECT id FROM {table} WHERE id=1 FOR UPDATE")
            b.exec_driver_sql("SET LOCAL lock_timeout='300ms'")
            try:
                b.exec_driver_sql(f"UPDATE {table} SET n=n+1 WHERE id=1")
            except DBAPIError as exc:
                assert sqlstate(exc) == "55P03"
            else:
                raise AssertionError("Expected lock timeout")
            b.rollback()
            a.rollback()
        for mode, expected in (("deadlock", "40P01"), ("serialization", "40001")):
            barrier = Barrier(2, timeout=15)

            def worker(key, mode=mode, barrier=barrier):
                with open_connection() as c:
                    try:
                        with c.begin():
                            if mode == "serialization":
                                c.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                                c.exec_driver_sql(f"SELECT sum(n) FROM {table}").one()
                            else:
                                c.exec_driver_sql(
                                    f"SELECT id FROM {table} WHERE id={key} FOR UPDATE"
                                )
                            barrier.wait()
                            dest = key if mode == "serialization" else 3 - key
                            c.exec_driver_sql(f"UPDATE {table} SET n=n+1 WHERE id={dest}")
                        return "committed"
                    except DBAPIError as exc:
                        return sqlstate(exc)

            with ThreadPoolExecutor(max_workers=2) as workers:
                assert set(workers.map(worker, (1, 2))) == {"committed", expected}
            print("observed", expected)
    finally:
        with open_connection() as cleanup, cleanup.begin():
            cleanup.exec_driver_sql(f"DROP TABLE {table}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "lane",
        choices=[
            "migrations",
            "contention",
            "privileges",
            "bootstrap",
            "connection-loss",
            "recovery-capture",
            "recovery-verify",
        ],
    )
    parser.add_argument("--owner-approved-lab-id", required=True)
    parser.add_argument("--recovery-inventory-id", type=UUID)
    args = parser.parse_args()
    marker, data, started = target(ROOT, args.owner_approved_lab_id)
    password = getpass("Dedicated lab operator password: ")

    def checked():
        current = target(ROOT, args.owner_approved_lab_id)
        if current != (marker, data, started):
            raise ValueError("Lab changed")
        return lab_engine(*current, password).connect()

    if args.lane == "migrations":
        with checked() as conn:
            migrations(conn)
    elif args.lane in ("recovery-capture", "recovery-verify"):
        if not args.recovery_inventory_id:
            raise ValueError("Owner-controlled recovery inventory required")
        directory = safe_path(ROOT / "recovery")
        path = directory / (str(args.recovery_inventory_id) + ".json")
        with checked() as c:
            c.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            if c.scalar(
                text("SELECT fenced FROM review_ops.maintenance_fence WHERE singleton")
            ) is not True or c.scalar(
                text("SELECT count(*) FROM rag_release_domains WHERE status<>'disabled'")
            ):
                raise ValueError("Recovery requires an independently fenced, disabled lab")
            summaries = {}
            for table in (
                "dataset_import_runs",
                "actor_authorization_versions",
                "rag_release_domains",
                "rag_review_mandates",
                "rag_review_sources",
                "duplicate_group_withdrawals",
                "duplicate_groups",
                "duplicate_group_members",
                "sla_mandates",
                "sla_clocks",
                "sla_assessments",
                "sla_adjustments",
                "sla_alerts",
                "sla_proposals",
                "duplicate_pairs",
                "duplicate_review_mandates",
                "duplicate_decisions",
                "rag_review_decisions",
                "rag_historical_approvals",
                "rag_resolution_attestations",
                "rag_generations",
                "rag_generation_integrity",
                "rag_query_projections",
                "rag_release_receipts",
                "rag_receipt_evidence",
                "audit_events",
            ):
                digest = hashlib.sha256()
                count = 0
                c.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
                query = f'SELECT to_jsonb(t)::text FROM public.{table} t ORDER BY (to_jsonb(t)::text) COLLATE "C"'
                for encoded in c.exec_driver_sql(query).scalars():
                    payload = encoded.encode()
                    digest.update(len(payload).to_bytes(8, "big") + payload)
                    count += 1
                summaries[table] = [count, digest.hexdigest()]
            inventory = {
                "migration": c.scalar(text("SELECT version_num FROM alembic_version")),
                "tables": summaries,
            }
        if args.lane == "recovery-capture":
            safe_path(path, missing_leaf=True)
            with path.open("x", encoding="utf8") as f:
                json.dump(inventory, f, sort_keys=True)
        elif json.loads(safe_path(path, regular_file=True).read_text(encoding="utf8")) != inventory:
            raise ValueError("Retained authority differs after restore")
    elif args.lane == "bootstrap":
        with checked() as c:
            c.execute(
                text("SELECT set_config('samadhan.approved_lab_id',:id,false)"),
                {"id": marker["id"]},
            )
            c.commit()
            # Bootstrap contains its own transaction; psycopg simple-query protocol.
            c.exec_driver_sql(Path(__file__).with_name("postgres_review_lab.sql").read_text())
            c.commit()
    elif args.lane == "privileges":
        with checked() as c:
            for role in (
                "samadhan_probe_reviewer",
                "samadhan_probe_observer",
                "samadhan_probe_preparer",
            ):
                for table in (
                    "duplicate_group_withdrawals",
                    "duplicate_groups",
                    "duplicate_group_members",
                    "sla_mandates",
                    "sla_clocks",
                    "sla_assessments",
                    "sla_adjustments",
                    "sla_alerts",
                    "sla_proposals",
                    "duplicate_pairs",
                    "duplicate_review_mandates",
                    "duplicate_decisions",
                    "rag_review_decisions",
                    "rag_historical_approvals",
                    "rag_review_sources",
                    "rag_resolution_attestations",
                    "rag_release_receipts",
                    "rag_receipt_evidence",
                ):
                    for priv in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                        assert (
                            c.scalar(
                                text("SELECT has_table_privilege(:r,:t,:p)"),
                                {"r": role, "t": "public." + table, "p": priv},
                            )
                            is False
                        )
                assert c.scalar(
                    text(
                        "SELECT has_function_privilege(:r,'review_ops.commit_review(uuid)','EXECUTE')"
                    ),
                    {"r": role},
                ) == (role == "samadhan_probe_reviewer")
    elif args.lane == "connection-loss":
        with checked() as victim, checked() as controller:
            victim_pid = victim.scalar(text("SELECT pg_backend_pid()"))
            assert controller.scalar(text("SELECT pg_backend_pid()")) != victim_pid
            marker_table = "public.lab_uncommitted_" + uuid4().hex
            victim.exec_driver_sql(f"CREATE TABLE {marker_table}(n int)")
            assert controller.scalar(
                text("SELECT pg_terminate_backend(:pid,5000)"), {"pid": victim_pid}
            )
            try:
                victim.commit()
            except DBAPIError as exc:
                if not exc.connection_invalidated and sqlstate(exc) not in {"57P01", "08006"}:
                    raise
                print("connection loss", sqlstate(exc), "invalidated", exc.connection_invalidated)
            else:
                raise AssertionError("Unexpected commit acknowledgement")
            assert (
                controller.scalar(text("SELECT to_regclass(:name)"), {"name": marker_table}) is None
            )
    else:
        contention(checked)
