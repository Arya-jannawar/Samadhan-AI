"""Explicit local-only composition for the fictional officer/citizen laboratory."""

import os
from pathlib import Path

from fastapi import Request
from sqlalchemy.engine import make_url
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

from app.api.v1 import actions, attachments, casework, duplicates, rag, sla, voice, whatsapp_sandbox, workflows
from app.api.v1.field_reviews import router as field_reviews_router
from app.api.v1.recurrence import router as recurrence_router
from app.core.config import settings
from app.core.whatsapp import WhatsAppSettings
from app.db.session import SessionLocal
from app.main import create_app
from app.services.intake_provider import lab_mock_allowed, resolve_intake_provider
from app.services.mock_delivery import lab_notifications
from app.services.voice_provider import GroqLabProvider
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
    from app.api.v1.agent_intake import router as agent_intake_router
    from app.api.v1.grievance_drafts import structured_router

    cloud = WhatsAppSettings()
    app = create_app(cloud=cloud if cloud.enabled else None)
    if os.environ.get("SAMADHAN_NATIVE_FIXTURE_PILOT") == "approved":
        from native_model_pilot import router as native_router

        app.include_router(native_router, prefix=settings.api_v1_prefix)
    app.include_router(structured_router, prefix=settings.api_v1_prefix)
    app.include_router(agent_intake_router, prefix=settings.api_v1_prefix)
    app.state.receipt_service = True
    app.state.routing_service = True
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
    if provider is not None and (type(provider) is not GroqLabProvider or not provider.available):
        raise ValueError("Only the reviewed fictional transport may be bound")
    app.state.voice_provider = provider
    app.state.approved_voice_fixture = approved_voice_fixture
    if intake_provider is not None and not lab_mock_allowed(intake_provider):
        raise ValueError("Structured intake provider is not available")
    intake_provider = resolve_intake_provider(intake_provider)
    app.state.intake_provider = intake_provider
    from catalog_sla import CatalogSla
    from judging_duplicates import RehearsalVectors
    from judging_duplicates import router as group_router

    from app.services.duplicates import DuplicateService

    duplicate_service = DuplicateService(SessionLocal, RehearsalVectors(lab_path().parent))
    app.dependency_overrides[duplicates.duplicate_service] = lambda: duplicate_service
    from app.rag.demo_historical import DemoHistoricalBackend, demo_release_enabled

    demo_rag = DemoHistoricalBackend() if demo_release_enabled() else None
    if demo_rag is not None:
        app.dependency_overrides[rag.recommendation_services] = lambda: demo_rag
    from desk_operations import router as desk_router

    if os.environ.get("SAMADHAN_LIVE_POLICY") == "1":
        import live_desk
        live_desk.initialize()
        app.router.lifespan_context = live_desk.timers
        app.dependency_overrides[rag.primary_sessions] = lambda: SessionLocal
        app.include_router(live_desk.router, prefix=settings.api_v1_prefix)
    if os.environ.get("SAMADHAN_DEMO_LOGIN", "1") == "1":
        import demo_login

        app.include_router(demo_login.router, prefix=settings.api_v1_prefix)
    app.include_router(desk_router, prefix=settings.api_v1_prefix)
    app.include_router(field_reviews_router, prefix=settings.api_v1_prefix)
    app.include_router(recurrence_router, prefix=settings.api_v1_prefix)
    app.include_router(group_router, prefix=settings.api_v1_prefix)
    deadlines = CatalogSla(SessionLocal)
    app.dependency_overrides[sla.sla_service] = lambda: deadlines
    runtime = WorkflowRuntime(
        Tools(
            SessionLocal,
            settings,
            provider=provider,
            receipt_service=True,
            sla=deadlines,
            duplicates=duplicate_service,
            rag=demo_rag,
        )
    )
    app.dependency_overrides[workflows.runtime] = lambda: runtime
    from judging_audit import router as audit_router
    from local_dictation import router as dictation_router

    app.include_router(audit_router, prefix=settings.api_v1_prefix)

    app.include_router(dictation_router, prefix=settings.api_v1_prefix)
    for module in (actions, attachments, casework, duplicates, sla, rag, voice, whatsapp_sandbox, workflows):
        app.include_router(module.router, prefix=settings.api_v1_prefix)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.url.path.endswith("/whatsapp/webhook"):
            return await call_next(request)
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
