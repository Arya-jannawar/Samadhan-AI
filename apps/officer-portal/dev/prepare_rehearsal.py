"""Create local fictional scenarios only in a new, owner-selected rehearsal."""

import json
import sys
from pathlib import Path

from fictional_authority import EMAIL, lab_path, seed_trace_smoke_case, setup
from judging_scenarios import seed
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import Category, User
from app.schemas.auth import RegisterRequest
from app.services.auth import register_user


def initialize(citizen_password, staff_password):
    folder = Path(lab_path()).parent
    if not (folder / ".browser-scenario").is_file():
        raise ValueError("Dedicated rehearsal required")
    with SessionLocal() as db:
        if (
            db.scalar(select(func.count()).select_from(User))
            or db.scalar(select(func.count()).select_from(Category)) != 30
        ):
            raise ValueError("Expected a fresh organizer-backed rehearsal")
    citizen = RegisterRequest(
        email="browser@phase9.example.com",
        display_name="Fictional citizen",
        password=citizen_password,
    )
    # Validate the staff password before writing either account.
    RegisterRequest(email=EMAIL, display_name="Fictional officer", password=staff_password)
    with SessionLocal() as db:
        register_user(db, citizen)
    setup(staff_password)
    parent = seed_trace_smoke_case()
    fixture = dict(seed(parent), parent=parent)
    (folder / "scenario.json").write_text(json.dumps(fixture, indent=2), "utf8")
    print("Citizen: browser@phase9.example.com   Staff: " + EMAIL)
    print("Original case: PHASE11-TRACE-FIXTURE   Transfer to: " + fixture["department_name"])
    print("Group: " + fixture["group"] + "   SLA proposal: " + fixture["proposal"])


if __name__ == "__main__":
    initialize(*json.load(sys.stdin))
