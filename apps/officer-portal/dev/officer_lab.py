"""Explicit local-only composition for the fictional officer/citizen laboratory."""

import os
from pathlib import Path

from fastapi import Request
from sqlalchemy.engine import make_url
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

from app.api.v1 import actions, casework, duplicates, rag, sla, voice, workflows
from app.core.config import settings
from app.db.session import SessionLocal
from app.main import create_app
from app.services.mock_delivery import lab_notifications
from app.services.voice_provider import GroqIntakeProvider, GroqLabProvider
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


def create_officer_lab(
    *,
    provider: GroqLabProvider | None = None,
    approved_voice_fixture: bytes | None = None,
    intake_provider=None,
):
    lab_path()
    app = create_app()
    app.state.receipt_service = True
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
    if provider is not None and (type(provider) is not GroqLabProvider or not provider.available):
        raise ValueError("Only the reviewed fictional transport may be bound")
    app.state.voice_provider = provider
    app.state.approved_voice_fixture = approved_voice_fixture
    if intake_provider is None:
        intake_provider = GroqIntakeProvider()
        if not intake_provider.available:
            intake_provider = None
    elif isinstance(intake_provider, GroqLabProvider):
        if type(intake_provider) is not GroqLabProvider or not intake_provider.available:
            raise ValueError("Only the reviewed fictional transport may be bound for intake")
    elif not intake_provider.available:
        raise ValueError("Structured intake provider is not available")
    app.state.intake_provider = intake_provider
    runtime = WorkflowRuntime(Tools(SessionLocal, settings, provider=provider, receipt_service=True))
    app.dependency_overrides[workflows.runtime] = lambda: runtime
    for module in (actions, casework, duplicates, sla, rag, voice, workflows):
        app.include_router(module.router, prefix=settings.api_v1_prefix)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if not request.client or request.client.host not in ("127.0.0.1", "::1"):
            return JSONResponse({"detail": "Local lab required"}, 403)
        token = lab_notifications.set(True)
        try:
            response = await call_next(request)
        finally:
            lab_notifications.reset(token)
        response.headers["Cache-Control"] = "no-store"
        return response

    return app
