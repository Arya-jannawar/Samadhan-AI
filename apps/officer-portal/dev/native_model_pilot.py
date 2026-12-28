"""Authenticated local demonstration of two explicitly approved fictional inputs."""

import json
import os
import subprocess
import threading
from pathlib import Path
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.api.v1.casework import Actor, Sessions, private
from app.core.errors import DomainError
from app.models import UserRole

ROOT = Path(__file__).resolve().parents[3]
router = APIRouter(prefix="/local-model-pilot", dependencies=[Depends(private)])
worker = threading.Lock()
last_run = 0.0


class FixtureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fixture: Literal["approved-pipe-sentence", "reviewed-semantic-roster"]
    consent: Literal["explicit"]
    language: Literal["en", "hi", "mr", "mixed"] = "en"


@router.post("/{task}")
def infer(
    task: Literal["intake", "speech", "semantic"],
    body: FixtureRequest,
    actor: Actor,
    sessions: Sessions,
):
    global last_run
    if os.getenv("SAMADHAN_NATIVE_FIXTURE_PILOT") != "approved":
        raise DomainError("pilot_withheld", "Local fixture pilot requires consent", 403)
    if (task == "semantic") != (body.fixture == "reviewed-semantic-roster"):
        raise DomainError("pilot_withheld", "Fixture does not match the requested pilot", 403)
    if task in ("intake", "semantic"):
        with sessions() as db:
            if (
                db.scalar(
                    select(UserRole.id)
                    .where(UserRole.user_id == actor.id, UserRole.department_id.is_not(None))
                    .limit(1)
                )
                is None
            ):
                raise DomainError("pilot_withheld", "Department role required", 403)
    if not worker.acquire(blocking=False):
        raise DomainError("pilot_busy", "A local model is running", 409)
    try:
        if monotonic() - last_run < 5:
            raise DomainError("pilot_busy", "Please wait before running another model", 429)
        last_run = monotonic()
        result = subprocess.run(
            [
                str(ROOT / ".venv/Scripts/python.exe"),
                "-B",
                *(
                    [str(ROOT / "tools/semantic_pilot.py")]
                    if task == "semantic"
                    else [
                        str(ROOT / "tools/run_native_pilot.py"),
                        "--language",
                        body.language,
                        task,
                    ]
                ),
            ],
            cwd=ROOT,
            capture_output=True,
            timeout=210,
            env={
                **os.environ,
                "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "services/api")]),
                "PYTHONUTF8": "1",
            },
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode or len(result.stdout) > 16384:
            raise ValueError("Worker withheld")
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise DomainError(
            "pilot_unavailable", "Local model unavailable. Check memory and verified assets.", 503
        ) from None
    finally:
        worker.release()
