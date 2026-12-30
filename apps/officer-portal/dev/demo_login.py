"""One-click access to fixed fictional users in the loopback policy lab only."""

from pathlib import Path
from typing import Literal

from demo_lab import CITIZEN_EMAIL, DEMO_PASSWORD, ensure_demo_lab
from fastapi import APIRouter, HTTPException, Request, Response
from officer_lab import lab_path

from app.api.v1.auth import login
from app.core.config import settings
from app.db.session import SessionLocal
from app.schemas.auth import LoginRequest, TokenResponse

router = APIRouter(prefix="/demo")
Role = Literal["citizen", "police", "duty", "supervisor", "senior"]


def credentials(folder: Path, role: Role) -> LoginRequest:
    email = f"{role}@phase9.example.com"
    if role == "citizen":
        return LoginRequest(email=CITIZEN_EMAIL, password=DEMO_PASSWORD)
    filename = f"{role}.txt" if role == "police" else "staff.txt"
    path = folder / filename
    if path.is_file():
        for line in path.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[-2] == email:
                return LoginRequest(email=email, password=parts[-1])
    return LoginRequest(email=email, password=DEMO_PASSWORD)


@router.post("/{role}", response_model=TokenResponse)
def sign_in(role: Role, request: Request, response: Response):
    port = 5173 if role == "citizen" else 5174
    origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    if (
        request.headers.get("origin") not in origins
        or request.headers.get("sec-fetch-site") != "same-origin"
    ):
        raise HTTPException(403, "Permission denied")
    ensure_demo_lab(fresh_report=role == "citizen")
    with SessionLocal() as db:
        return login(credentials(lab_path().parent, role), response, db, settings)


if __name__ == "__main__":
    ensure_demo_lab()
