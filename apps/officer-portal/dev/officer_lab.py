"""Explicit local-only composition for the fictional officer/citizen laboratory."""

import os
from pathlib import Path

from fastapi import Request
from sqlalchemy.engine import make_url
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

from app.api.v1 import casework, duplicates, rag, sla, workflows
from app.core.config import settings
from app.db.session import SessionLocal
from app.main import create_app
from app.workflow.runtime import WorkflowRuntime
from app.workflow.tools import Tools


def lab_path():
    url = make_url(settings.database_url)
    root = os.environ.get("SAMADHAN_OFFICER_LAB")
    if (
        not root
        or not settings.auth_enabled
        or url.get_backend_name() != "sqlite"
        or not url.database
    ):
        raise RuntimeError("An explicit authenticated SQLite officer lab is required")
    folder = Path(root).resolve(strict=True)
    db = Path(url.database).resolve(strict=True)
    if db != folder / "fictional.sqlite" or not (folder / ".fictional-lab").is_file():
        raise RuntimeError("Use a dedicated marked fictional lab")
    return db


def create_officer_lab():
    lab_path()
    app = create_app()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
    runtime = WorkflowRuntime(Tools(SessionLocal, settings))
    app.dependency_overrides[workflows.runtime] = lambda: runtime
    for module in (casework, duplicates, sla, rag, workflows):
        app.include_router(module.router, prefix=settings.api_v1_prefix)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if not request.client or request.client.host not in ("127.0.0.1", "::1"):
            return JSONResponse({"detail": "Local lab required"}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    return app
