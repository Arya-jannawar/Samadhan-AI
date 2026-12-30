"""Stable demo accounts, credentials file, and live grievances for local lab portals."""

from datetime import UTC, datetime
from pathlib import Path

from officer_lab import lab_path
from sqlalchemy import func, select

from app.core.passwords import hash_password
from app.db.session import SessionLocal
from app.models import (
    ActorAuthorizationVersion,
    Category,
    Department,
    Grievance,
    GrievanceDraft,
    Role,
    User,
)
from app.schemas.auth import RegisterRequest
from app.services.auth import register_user
from app.services.release_writers import set_role_assignment

DEMO_PASSWORD = "Demo-Lab-2026!"
CITIZEN_EMAIL = "citizen@phase9.example.com"
OFFICER_EMAIL = "officer@phase9.example.com"
STAFF = (
    ("duty", "Duty officer"),
    ("supervisor", "Supervisor"),
    ("senior", "Senior officer"),
)


def _folder() -> Path:
    return lab_path().parent


def _write_credentials() -> None:
    folder = _folder()
    lines = [
        "# Samadhan local lab — fictional accounts only.",
        f"# Password for all listed accounts: {DEMO_PASSWORD}",
        f"citizen   {CITIZEN_EMAIL}",
        f"officer   {OFFICER_EMAIL}",
        "police    police@phase9.example.com",
    ]
    for role_key, title in STAFF:
        lines.append(f"{role_key:<10} {role_key}@phase9.example.com  ({title})")
    lines += [
        "",
        "Citizen portal: Try citizen demo (adds a new sample grievance each time).",
        "Officer portal: demo role buttons — duty / police / supervisor / senior.",
    ]
    (folder / "demo-credentials.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _grant(db, user_id, role_id, department_id) -> None:
    with SessionLocal.begin() as grant_db:
        set_role_assignment(grant_db, user_id, role_id, department_id, granted=True)


def _upsert_staff(db, *, email: str, display_name: str, department_id, role_id) -> None:
    pwd = DEMO_PASSWORD
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, display_name=display_name, password_hash=hash_password(pwd))
        db.add(user)
        db.flush()
        db.add(ActorAuthorizationVersion(actor_id=user.id, version=1))
    else:
        user.password_hash = hash_password(pwd)
        user.display_name = display_name
    db.commit()
    _grant(db, user.id, role_id, department_id)


def ensure_accounts() -> None:
    lab_path()
    folder = _folder()
    pwd = DEMO_PASSWORD
    if not db_scalar_user(CITIZEN_EMAIL):
        with SessionLocal() as db:
            register_user(
                db,
                RegisterRequest(email=CITIZEN_EMAIL, display_name="Demo citizen", password=pwd),
            )
    with SessionLocal() as db:
        water = db.scalar(select(Department).where(Department.external_id == "D002"))
        police_dep = db.scalar(select(Department).where(Department.external_id == "D016"))
        fictional = db.scalar(select(Department).where(Department.external_id == "phase9-fictional"))
        role = db.scalar(select(Role.id).where(Role.code == "department_admin"))
        if not all((water, police_dep, fictional, role)):
            raise RuntimeError("Run CSV import and migrations before demo login")
        if not db.scalar(select(User.id).where(User.email == "police@phase9.example.com")):
            from fictional_authority import provision_reviewer

            provision_reviewer("police@phase9.example.com", "D016", pwd)
        else:
            user = db.scalar(select(User).where(User.email == "police@phase9.example.com"))
            user.password_hash = hash_password(pwd)
            db.commit()
            _grant(db, user.id, role, police_dep.id)
        for role_key, title in STAFF:
            _upsert_staff(
                db,
                email=f"{role_key}@phase9.example.com",
                display_name=title,
                department_id=water.id,
                role_id=role,
            )
        officer = db.scalar(select(User).where(User.email == OFFICER_EMAIL))
        if officer:
            officer.password_hash = hash_password(pwd)
            db.commit()
            for dep_id in (fictional.id, water.id):
                _grant(db, officer.id, role, dep_id)
    staff_path = folder / "staff.txt"
    staff_path.write_text(
        "".join(f"{title} {key}@phase9.example.com {pwd}\n" for key, title in STAFF),
        encoding="utf-8",
    )
    for name, email in (("citizen", CITIZEN_EMAIL), ("police", "police@phase9.example.com")):
        (folder / f"{name}.txt").write_text(f"{email} {pwd}\n", encoding="utf-8")
    _write_credentials()


def db_scalar_user(email: str) -> str | None:
    with SessionLocal() as db:
        return db.scalar(select(User.id).where(User.email == email))


def ensure_baseline_grievances() -> None:
    with SessionLocal() as db:
        owner = db.scalar(select(User.id).where(User.email == CITIZEN_EMAIL))
        if not owner:
            return
        if db.scalar(
            select(func.count()).select_from(Grievance).where(Grievance.owner_id == owner)
        ):
            return
    raise_sample_grievance(
        note="Duplicate demo A: drinking water pipeline burst near MG Road ward 12.",
        locality="MG Road ward 12",
    )
    raise_sample_grievance(
        note="Duplicate demo B: same pipeline burst MG Road ward 12 — multiple households.",
        locality="MG Road ward 12",
    )
    raise_sample_grievance(
        note="Sensitive demo: confidential workplace grievance requiring human review.",
        category_external="C017",
        human_review=True,
        locality="Withheld",
    )


def raise_sample_grievance(
    *,
    note: str | None = None,
    category_external: str = "C003",
    locality: str = "Demo ward",
    taluka: str = "Nanded",
    human_review: bool = False,
) -> str | None:
    lab_path()
    now = datetime.now(UTC)
    with SessionLocal.begin() as db:
        owner = db.scalar(select(User.id).where(User.email == CITIZEN_EMAIL))
        water_cat = db.scalar(select(Category).where(Category.external_id == category_external))
        water = (
            db.get(Department, water_cat.responsible_department_id) if water_cat else None
        )
        if not all((owner, water, water_cat)):
            return None
        n = db.scalar(select(func.count()).select_from(Grievance)) or 0
        reference = f"DEMO-AUTO-{n + 1:04d}"
        while db.scalar(select(Grievance.id).where(Grievance.reference == reference).limit(1)):
            n += 1
            reference = f"DEMO-AUTO-{n + 1:04d}"
        text = note or (
            "Demo report: drinking water pipeline leakage near ward office. "
            "Filed via one-click citizen demo."
        )
        draft = GrievanceDraft(
            owner_id=owner,
            confirmed_by_id=owner,
            confirmed_at=now,
            state="confirmed",
            proposed_category_id=water_cat.id,
            language="en",
            complaint_text=text,
            locality=locality,
            taluka=taluka,
        )
        db.add(draft)
        db.flush()
        sensitive = bool(water_cat.is_sensitive)
        hiding = bool(water_cat.is_identity_hiding)
        db.add(
            Grievance(
                owner_id=owner,
                source_draft_id=draft.id,
                reference=reference,
                language="en",
                complaint_text=text,
                status="routed",
                department_id=water.id,
                category_id=water_cat.id,
                sensitive_snapshot=sensitive,
                identity_hiding_snapshot=hiding,
                human_review_required=human_review or sensitive or hiding,
                locality=draft.locality,
                taluka=draft.taluka,
                created_at=now,
            )
        )
        return reference


def ensure_demo_lab(*, fresh_report: bool = False) -> None:
    ensure_accounts()
    ensure_baseline_grievances()
    if fresh_report:
        raise_sample_grievance()