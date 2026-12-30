"""Seed live grievances for local lab dashboards. CSV history does not populate these tables."""

from datetime import UTC, datetime
from officer_lab import lab_path
from sqlalchemy import func, select

from app.core.passwords import hash_password
from app.db.session import SessionLocal
from app.models import Category, Department, Grievance, GrievanceDraft, Role, User
from app.services.release_writers import set_role_assignment

CITIZEN = "one@gmail.com"
OFFICER = "officer@phase9.example.com"
LAB_OFFICER_PASSWORD = "Lab-Officer-2026!"
LAB_CITIZEN_PASSWORD = "Lab-Citizen-2026!"


def seed() -> None:
    lab_path()
    now = datetime.now(UTC)
    with SessionLocal() as db:
        owner_id = db.scalar(select(User.id).where(User.email == CITIZEN))
        if owner_id and db.scalar(
            select(func.count()).select_from(Grievance).where(Grievance.owner_id == owner_id)
        ):
            print("grievances already present for", CITIZEN, "; skipping seed")
            return
    with SessionLocal() as db:
        officer = db.scalar(select(User.id).where(User.email == OFFICER))
        water = db.scalar(select(Department).where(Department.external_id == "D002"))
        role = db.scalar(select(Role.id).where(Role.code == "department_admin"))
        if water and role and officer:
            with SessionLocal.begin() as grant_db:
                set_role_assignment(grant_db, officer, role, water.id, granted=True)
    with SessionLocal.begin() as db:
        owner = db.scalar(select(User.id).where(User.email == CITIZEN))
        officer = db.scalar(select(User.id).where(User.email == OFFICER))
        fictional = db.scalar(
            select(Department).where(Department.external_id == "phase9-fictional")
        )
        water = db.scalar(select(Department).where(Department.external_id == "D002"))
        fixture_cat = db.scalar(
            select(Category).where(Category.external_id == "phase9-fixture")
        )
        water_cat = db.scalar(select(Category).where(Category.external_id == "C003"))
        if not all((owner, officer, fictional, fixture_cat)):
            raise RuntimeError("Lab accounts or fictional catalog missing; run migrations first")
        db.get(User, officer).password_hash = hash_password(LAB_OFFICER_PASSWORD)
        citizen = db.get(User, owner)
        if citizen:
            citizen.password_hash = hash_password(LAB_CITIZEN_PASSWORD)

        def add_case(
            *,
            reference: str,
            text: str,
            status: str,
            department_id,
            category_id=None,
            human_review: bool = False,
        ) -> None:
            draft = GrievanceDraft(
                owner_id=owner,
                confirmed_by_id=owner,
                confirmed_at=now,
                state="confirmed",
                proposed_category_id=category_id,
                language="en",
                complaint_text=text,
                locality="Fictional ward",
                taluka="Nanded",
            )
            db.add(draft)
            db.flush()
            case = Grievance(
                owner_id=owner,
                source_draft_id=draft.id,
                reference=reference,
                language="en",
                complaint_text=text,
                status=status,
                department_id=department_id,
                category_id=category_id,
                sensitive_snapshot=False,
                identity_hiding_snapshot=False,
                human_review_required=human_review,
                locality=draft.locality,
                taluka=draft.taluka,
                created_at=now,
            )
            db.add(case)

        add_case(
            reference="DEMO-LAB-001",
            text="The park lights failed last night near the main square.",
            status="routed",
            department_id=fictional.id,
            category_id=fixture_cat.id,
        )
        add_case(
            reference="DEMO-LAB-002",
            text="Repeated water pipeline leakage on MG Road needs inspection.",
            status="in_progress",
            department_id=water.id if water and water_cat else fictional.id,
            category_id=water_cat.id if water_cat else fixture_cat.id,
        )
        add_case(
            reference="DEMO-LAB-003",
            text="Street complaint pending classification after citizen submission.",
            status="awaiting_human_review",
            department_id=None,
            human_review=True,
        )
    print("seeded live grievances for citizen and officer dashboards")
    print(f"officer login: {OFFICER} / {LAB_OFFICER_PASSWORD}")
    print(f"citizen login: {CITIZEN} / {LAB_CITIZEN_PASSWORD}")


if __name__ == "__main__":
    seed()