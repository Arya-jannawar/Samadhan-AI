"""One-click access to fixed fictional users in the loopback policy lab only."""

import secrets
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fictional_authority import provision_reviewer
from officer_lab import lab_path
from sqlalchemy import select

from app.api.v1.auth import login
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.services.auth import register_user

router = APIRouter(prefix="/demo")
Role = Literal["citizen", "police", "duty", "supervisor", "senior"]


def prepare_accounts():
    folder = lab_path().parent
    for role in ("citizen", "police"):
        email = f"{role}@phase9.example.com"
        path = folder / f"{role}.txt"
        with SessionLocal() as db:
            if db.scalar(select(User.id).where(User.email == email)):
                continue
        password = secrets.token_urlsafe(24)
        if role == "police":
            provision_reviewer(email, "D016", password)
        else:
            with SessionLocal() as db:
                register_user(
                    db, RegisterRequest(email=email, display_name="Demo citizen", password=password)
                )
        path.touch(mode=0o600, exist_ok=False)
        path.write_text(f"{email} {password}\n")


def credentials(folder: Path, role: Role) -> LoginRequest:
    filename = f"{role}.txt" if role in ("citizen", "police") else "staff.txt"
    path = folder / filename
    if path.is_file():
        for line in path.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[-2] == f"{role}@phase9.example.com":
                return LoginRequest(email=parts[-2], password=parts[-1])
    raise HTTPException(503, "Demo account unavailable")


@router.post("/{role}", response_model=TokenResponse)
def sign_in(role: Role, request: Request, response: Response):
    port = 5173 if role == "citizen" else 5174
    origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    if (
        request.headers.get("origin") not in origins
        or request.headers.get("sec-fetch-site") != "same-origin"
    ):
        raise HTTPException(403, "Permission denied")
    with SessionLocal() as db:
        return login(credentials(lab_path().parent, role), response, db, settings)


if __name__ == "__main__":
    prepare_accounts()
