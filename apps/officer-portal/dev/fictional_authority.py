"""Explicit local test setup. No HTTP grant endpoint or default password."""

import argparse
from datetime import UTC, datetime
from getpass import getpass

from officer_lab import lab_path
from sqlalchemy import select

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
from app.models.casework import CaseMandate
from app.services.casework import HIDDEN, INITIAL, SENSITIVE
from app.services.release_writers import set_role_assignment

EMAIL = "officer@phase9.example.com"


def setup(password):
    lab_path()
    with SessionLocal.begin() as db:
        if db.scalar(select(User.id).where(User.email == EMAIL)):
            raise ValueError("Fictional staff already configured")
        dept = Department(external_id="phase9-fictional", name="Fictional Civic Services")
        user = User(
            email=EMAIL, display_name="Fictional reviewer", password_hash=hash_password(password)
        )
        db.add_all([dept, user])
        db.flush()
        db.add(ActorAuthorizationVersion(actor_id=user.id, version=1))
        db.add(
            Category(
                external_id="phase9-fixture",
                name="Fictional civic issue",
                responsible_department_id=dept.id,
                is_sensitive=False,
                is_identity_hiding=False,
            )
        )
        from app.services.routine_receipt import SERVICE
        db.add(Category(external_id=SERVICE, name="Replacement tracking receipt",
                        responsible_department_id=dept.id, is_sensitive=False,
                        is_identity_hiding=False, source_payload={"auto_resolution_allowed": True}))
        actor, department = user.id, dept.id
        role = db.scalar(select(Role.id).where(Role.code == "department_admin"))
    with SessionLocal.begin() as db:
        set_role_assignment(db, actor, role, department, granted=True)


def provision_reviewer(email, department_code, password):
    """Owner-operated local staffing. Creating a new identity cannot take over an existing one."""
    from pydantic import EmailStr, TypeAdapter

    lab_path()
    email = str(TypeAdapter(EmailStr).validate_python(email)).lower()
    if len(password) < 12:
        raise ValueError("Password must have at least 12 characters")
    with SessionLocal.begin() as db:
        dept = db.scalar(select(Department).where(Department.external_id == department_code))
        role = db.scalar(select(Role.id).where(Role.code == "department_admin"))
        if not dept or not role or db.scalar(select(User.id).where(User.email == email)):
            raise ValueError("Unknown department or account already exists")
        user = User(email=email, display_name=f"{dept.external_id} duty reviewer",
                    password_hash=hash_password(password))
        db.add(user)
        db.flush()
        db.add(ActorAuthorizationVersion(actor_id=user.id, version=1))
        db.flush()
        set_role_assignment(db, user.id, role, dept.id, granted=True)


def grant(reference):
    lab_path()
    with SessionLocal.begin() as db:
        case = db.scalar(
            select(Grievance)
            .join(User, User.id == Grievance.owner_id)
            .where(
                Grievance.reference == reference,
                User.email.endswith("@phase9.example.com"),
                Grievance.source_draft_id.is_not(None),
                Grievance.department_id.is_(None),
            )
        )
        actor = db.scalar(select(User.id).where(User.email == EMAIL))
        dep = db.scalar(select(Department.id).where(Department.external_id == "phase9-fictional"))
        if not all((actor, dep, case)):
            raise ValueError("Expected an unassigned fictional lab case and configured staff")
        for code in (INITIAL, SENSITIVE, HIDDEN):
            db.add(
                CaseMandate(
                    actor_id=actor, department_id=dep, grievance_id=case.id, permission=code
                )
            )


def enable_fictional_auditor():
    """Explicitly grant the existing global admin role only in the marked disposable lab."""
    lab_path()
    with SessionLocal.begin() as db:
        actor = db.scalar(select(User.id).where(User.email == EMAIL))
        role = db.scalar(select(Role.id).where(Role.code == "system_admin"))
        if actor is None or role is None:
            raise ValueError("Configure fictional staff first")
        set_role_assignment(db, actor, role, None, granted=True)


def seed_trace_smoke_case():
    """Independent ordinary-case fixture for the browser test. Never relax an existing case."""
    lab_path()
    with SessionLocal.begin() as db:
        owner = db.scalar(select(User.id).where(User.email == "browser@phase9.example.com"))
        category = db.scalars(
            select(Category).where(Category.external_id == "phase9-fixture")
        ).one()
        if (
            owner is None
            or category.is_sensitive is not False
            or category.is_identity_hiding is not False
        ):
            raise ValueError("Expected reviewed fictional browser inputs")
        draft = GrievanceDraft(
            owner_id=owner,
            confirmed_by_id=owner,
            confirmed_at=datetime.now(UTC),
            state="confirmed",
            complaint_text=("The park lights failed last night. Residents are upset and frustrated "
                          "about repeated delays. The park lights remain dark."),
            language="en",
        )
        db.add(draft)
        db.flush()
        case = Grievance(
            source_draft_id=draft.id,
            reference="PHASE11-TRACE-FIXTURE",
            owner_id=owner,
            complaint_text=draft.complaint_text,
            language="en",
            status="routed",
            department_id=category.responsible_department_id,
            category_id=category.id,
            sensitive_snapshot=False,
            identity_hiding_snapshot=False,
            human_review_required=False,
        )
        db.add(case)
        db.flush()
        return case.id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    opts = parser.add_mutually_exclusive_group(required=True)
    opts.add_argument("--create-fictional-staff", action="store_true")
    opts.add_argument("--grant-fictional-case", metavar="REFERENCE")
    opts.add_argument("--enable-fictional-auditor", action="store_true")
    args = parser.parse_args()
    if args.create_fictional_staff:
        setup(getpass("New fictional staff password: "))
    elif args.enable_fictional_auditor:
        enable_fictional_auditor()
    else:
        grant(args.grant_fictional_case)
