"""Consistent SQLite backup, checksum verification, and isolated restore check."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

TABLES_TO_COUNT = (
    "users",
    "departments",
    "categories",
    "historical_grievances",
    "grievances",
    "grievance_drafts",
    "whatsapp_notifications",
    "audit_events",
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _counts(db_path: Path) -> dict[str, int]:
    conn = sqlite3.connect(str(db_path))
    try:
        existing = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        out = {}
        for tbl in TABLES_TO_COUNT:
            if tbl in existing:
                out[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        return out
    finally:
        conn.close()


def backup_sqlite(source: Path, dest: Path) -> dict:
    if not source.exists():
        raise FileNotFoundError(f"Source database not found: {source}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(source))
    dst = sqlite3.connect(str(dest))
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()

    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "source": str(source),
        "backup": str(dest),
        "sha256": _sha256(dest),
        "bytes": dest.stat().st_size,
        "counts": _counts(dest),
    }
    manifest_path = dest.with_suffix(dest.suffix + ".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def verify_backup(backup_path: Path) -> dict:
    manifest_path = backup_path.with_suffix(backup_path.suffix + ".manifest.json")
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual_sha = _sha256(backup_path)
    if actual_sha != manifest["sha256"]:
        raise ValueError("SHA-256 mismatch on backup file")
    actual_counts = _counts(backup_path)
    if actual_counts != manifest["counts"]:
        raise ValueError("Table row counts mismatch on backup file")
    conn = sqlite3.connect(str(backup_path))
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise ValueError(f"SQLite integrity_check failed: {integrity}")
    finally:
        conn.close()
    return {"status": "verified", "sha256": actual_sha, "counts": actual_counts}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Railway SQLite backup & verification")
    parser.add_argument("--source", type=Path, help="Source SQLite database path")
    parser.add_argument("--dest", type=Path, help="Destination backup path")
    parser.add_argument("--verify", type=Path, help="Verify an existing backup file")
    args = parser.parse_args(argv)

    if args.verify:
        print(json.dumps(verify_backup(args.verify), indent=2))
        return 0
    if args.source and args.dest:
        print(json.dumps(backup_sqlite(args.source, args.dest), indent=2))
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
