"""Idempotent Railway initialization: organizer dataset import & production staff accounts."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "services" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.email import normalize_email  # noqa: E402
from app.core.passwords import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import ActorAuthorizationVersion, Department, Role, User, UserRole  # noqa: E402
from app.services.dataset_importer import OfficialDatasetImporter  # noqa: E402


def _find_dataset_file(dataset_dir: Path, prefix: str) -> Path:
    matches = sorted(dataset_dir.glob(f"{prefix}*.csv"))
    if not matches:
        raise FileNotFoundError(f"Missing {prefix}*.csv in {dataset_dir}")
    return matches[0]


def import_organizer_datasets(db: Session, dataset_dir: Path) -> dict:
    paths = {
        "department_directory": _find_dataset_file(dataset_dir, "department_directory"),
        "grievance_category_master": _find_dataset_file(dataset_dir, "grievance_category_master"),
        "mock_grievance_history": _find_dataset_file(dataset_dir, "mock_grievance_history"),
    }
    report, results = OfficialDatasetImporter(db, paths).import_hackfusion()
    db.commit()
    return {
        "outcome": report.outcome,
        "counts": report.counts,
        "imported_batches": len(results),
        "findings": [f.__dict__ for f in report.findings],
    }


def _ensure_staff_account(
    db: Session,
    *,
    email_raw: str,
    password: str,
    display_name: str,
    role_code: str,
    department_id: str | None = None,
) -> str:
    email = normalize_email(email_raw)
    if len(password) < 12:
        raise ValueError(f"Password for {role_code} must be at least 12 characters")
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        return "exists"

    scope_type = "department" if department_id else "global"
    role = db.scalar(
        select(Role).where(Role.code == role_code, Role.scope_type == scope_type)
    )
    if role is None:
        raise RuntimeError(f"Role {role_code} ({scope_type}) not found; run alembic upgrade head")

    user = User(email=email, password_hash=hash_password(password), display_name=display_name)
    db.add(user)
    db.flush()
    db.add(ActorAuthorizationVersion(actor_id=user.id, version=1))
    db.add(
        UserRole(
            user_id=user.id,
            role_id=role.id,
            scope_type=scope_type,
            department_id=department_id,
        )
    )
    return "created"


def init_staff_accounts(db: Session) -> dict[str, str]:
    out: dict[str, str] = {}
    admin_email = os.environ.get("SAMADHAN_ADMIN_EMAIL", "").strip()
    admin_pw = os.environ.get("SAMADHAN_ADMIN_PASSWORD", "")
    if admin_email or admin_pw:
        if not (admin_email and admin_pw):
            raise ValueError("Both SAMADHAN_ADMIN_EMAIL and SAMADHAN_ADMIN_PASSWORD are required")
        out["admin"] = _ensure_staff_account(
            db,
            email_raw=admin_email,
            password=admin_pw,
            display_name=os.environ.get("SAMADHAN_ADMIN_NAME", "System Administrator"),
            role_code="system_admin",
        )

    off_email = os.environ.get("SAMADHAN_OFFICER_EMAIL", "").strip()
    off_pw = os.environ.get("SAMADHAN_OFFICER_PASSWORD", "")
    if off_email or off_pw:
        if not (off_email and off_pw):
            raise ValueError("Both SAMADHAN_OFFICER_EMAIL and SAMADHAN_OFFICER_PASSWORD are required")
        dep_ext = os.environ.get("SAMADHAN_OFFICER_DEPARTMENT_EXT_ID", "").strip()
        dep = (
            db.scalar(select(Department).where(Department.external_id == dep_ext))
            if dep_ext
            else db.scalar(select(Department).order_by(Department.id))
        )
        if dep is None:
            raise RuntimeError("No department available for officer scope; import datasets first")
        out["officer"] = _ensure_staff_account(
            db,
            email_raw=off_email,
            password=off_pw,
            display_name=os.environ.get("SAMADHAN_OFFICER_NAME", "Duty Officer"),
            role_code="officer",
            department_id=dep.id,
        )

    db.commit()
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Samadhan AI Railway initialization")
    parser.add_argument("--import-datasets", type=Path, help="Directory with organizer CSVs")
    parser.add_argument("--init-accounts", action="store_true", help="Create admin/officer from env")
    args = parser.parse_args(argv)

    result: dict = {}
    with SessionLocal() as db:
        if args.import_datasets:
            result["datasets"] = import_organizer_datasets(db, args.import_datasets)
        if args.init_accounts:
            result["accounts"] = init_staff_accounts(db)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
