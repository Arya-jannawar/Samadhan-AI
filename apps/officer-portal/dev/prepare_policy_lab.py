"""Bootstrap an empty marked lab with V1 history and fictional scoped accounts."""

import os
import secrets
from pathlib import Path

from officer_lab import lab_path
from sqlalchemy import select

from app.core.passwords import hash_password
from app.db.session import SessionLocal, engine
from app.models import ActorAuthorizationVersion, Department, Role, User, UserRole
from app.services.dataset_importer import OfficialDatasetImporter
from app.services.live_cases import Lab, Roster
from app.services.live_policy import ROOT, read_policy
from app.services.review_source import APPROVED_HASHES


def prepare():
    folder = Path(lab_path()).parent
    Lab.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)):
            raise ValueError("Use a fresh lab")
    with SessionLocal() as db:
        paths = {k: ROOT / "official" / (k + ".csv") for k in APPROVED_HASHES}
        report, results = OfficialDatasetImporter(db, paths).import_hackfusion(
            review_dataset="official_historical"
        )
        if not results:
            raise ValueError(report.outcome)
    # Create credentials only for the new accounts in this transaction.
    temporary = folder / ("staff-" + secrets.token_hex(8) + ".tmp")
    with (
        temporary.open("x", opener=lambda path, flags: os.open(path, flags, 0o600)) as credentials,
        SessionLocal.begin() as db,
    ):
        known = set(db.scalars(select(Department.external_id)))
        # Pre-provision scopes for the eight specialist teams before routing starts.
        for code, d in read_policy("V2")["departments"].items():
            if code not in known:
                db.add(Department(external_id=code, name=d["department_name"], source_payload=d))
        db.flush()
        for level, title in enumerate(("Duty officer", "Supervisor", "Senior officer")):
            password = secrets.token_urlsafe(20)
            email = ("duty", "supervisor", "senior")[level] + "@phase9.example.com"
            user = User(email=email, display_name=title, password_hash=hash_password(password))
            db.add(user)
            db.flush()
            db.add(ActorAuthorizationVersion(actor_id=user.id, version=1))
            db.add(Roster(level=level, actor=user.id))
            db.flush()
            for dep in db.scalars(select(Department.id)):
                role = db.scalar(select(Role.id).where(Role.code == "department_admin"))
                db.add(
                    UserRole(
                        user_id=user.id, role_id=role, department_id=dep, scope_type="department"
                    )
                )
            if level == 2:
                role = db.scalar(select(Role.id).where(Role.code == "system_admin"))
                db.add(UserRole(user_id=user.id, role_id=role, scope_type="global"))
            print(title, email, password, file=credentials, flush=True)
    temporary.replace(folder / "staff.txt")


if __name__ == "__main__":
    prepare()
