"""Explicit local test setup. No HTTP grant endpoint or default password."""

import argparse
from getpass import getpass

from officer_lab import lab_path
from sqlalchemy import select

from app.core.passwords import hash_password
from app.db.session import SessionLocal
from app.models import ActorAuthorizationVersion, Category, Department, Grievance, Role, User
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
        actor, department = user.id, dept.id
        role = db.scalar(select(Role.id).where(Role.code == "department_admin"))
    with SessionLocal.begin() as db:
        set_role_assignment(db, actor, role, department, granted=True)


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    opts = parser.add_mutually_exclusive_group(required=True)
    opts.add_argument("--create-fictional-staff", action="store_true")
    opts.add_argument("--grant-fictional-case", metavar="REFERENCE")
    args = parser.parse_args()
    if args.create_fictional_staff:
        setup(getpass("New fictional staff password: "))
    else:
        grant(args.grant_fictional_case)
