import asyncio
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import attachments, casework, duplicates, rag, sla, voice, workflows
from app.api.v1.agent_intake import router as agent_intake_router
from app.api.v1.auth import router as auth_router
from app.api.v1.field_reviews import router as field_reviews_router
from app.api.v1.gmail import gmail_router
from app.api.v1.grievance_drafts import router as draft_router
from app.api.v1.grievance_drafts import structured_router
from app.api.v1.grievances import router as grievance_router
from app.api.v1.integrations import router as integrations_router
from app.api.v1.live_policy import router as live_policy_router
from app.api.v1.omnichannel import router as omnichannel_router
from app.api.v1.privacy import router as privacy_router
from app.api.v1.recurrence import router as recurrence_router
from app.api.v1.whatsapp import cloud_router
from app.core.config import settings
from app.core.errors import DomainError, domain_error_handler
from app.core.gmail import GmailSettings
from app.core.logging import configure_logging, request_correlation_id
from app.core.whatsapp import WhatsAppSettings
from app.db.session import SessionLocal, get_db
from app.services.auth import event
from app.services.intake_provider import resolve_intake_provider
from app.services.scheduler import scheduler_loop
from app.workflow.runtime import WorkflowRuntime
from app.workflow.tools import Tools


def create_app(
    *, cloud: WhatsAppSettings | None = None, gmail: GmailSettings | None = None
) -> FastAPI:
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop_event = asyncio.Event()
        task: asyncio.Task | None = None
        if settings.scheduler_enabled:
            task = asyncio.create_task(
                scheduler_loop(
                    stop_event,
                    cloud=cloud,
                    gmail=gmail,
                    interval_seconds=settings.scheduler_interval_seconds,
                )
            )
        try:
            yield
        finally:
            stop_event.set()
            if task is not None:
                await task

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Correlation-ID"],
        )
    app.add_exception_handler(DomainError, domain_error_handler)
    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(draft_router, prefix=settings.api_v1_prefix)
    app.include_router(structured_router, prefix=settings.api_v1_prefix)
    app.include_router(agent_intake_router, prefix=settings.api_v1_prefix)
    app.include_router(grievance_router, prefix=settings.api_v1_prefix)
    app.include_router(omnichannel_router, prefix=settings.api_v1_prefix)
    app.include_router(integrations_router, prefix=settings.api_v1_prefix)
    app.include_router(privacy_router, prefix=settings.api_v1_prefix)
    app.include_router(casework.router, prefix=settings.api_v1_prefix)
    app.include_router(live_policy_router, prefix=settings.api_v1_prefix)
    app.include_router(workflows.router, prefix=settings.api_v1_prefix)
    app.include_router(sla.router, prefix=settings.api_v1_prefix)
    app.include_router(duplicates.router, prefix=settings.api_v1_prefix)
    app.include_router(attachments.router, prefix=settings.api_v1_prefix)
    app.include_router(field_reviews_router, prefix=settings.api_v1_prefix)
    app.include_router(recurrence_router, prefix=settings.api_v1_prefix)
    app.include_router(rag.router, prefix=settings.api_v1_prefix)
    app.include_router(voice.router, prefix=settings.api_v1_prefix)
    app.state.receipt_service = True
    app.state.routing_service = True
    app.state.intake_provider = resolve_intake_provider()
    app.dependency_overrides[workflows.runtime] = lambda: WorkflowRuntime(
        Tools(
            SessionLocal,
            provider=app.state.intake_provider,
            rag=rag.recommendation_services(),
        )
    )
    if cloud and cloud.enabled:
        if not settings.auth_enabled:
            raise ValueError("WhatsApp requires SAMADHAN_AUTH_ENABLED=true")
        app.include_router(cloud_router(cloud), prefix=settings.api_v1_prefix)
    if gmail and gmail.enabled:
        if not settings.auth_enabled:
            raise ValueError("Gmail requires SAMADHAN_AUTH_ENABLED=true")
        app.include_router(gmail_router(gmail), prefix=settings.api_v1_prefix)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        safe_details = {
            "Invalid credentials",
            "Permission denied",
            "Authentication unavailable",
            "service unavailable",
            "Not Found",
            "Method Not Allowed",
        }
        detail = (
            exc.detail
            if isinstance(exc.detail, str) and exc.detail in safe_details
            else "Request failed"
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": detail, "correlation_id": request.state.correlation_id},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        if request.url.path == f"{settings.api_v1_prefix}/auth/register":
            event("registration_failure")
        elif request.url.path == f"{settings.api_v1_prefix}/auth/login":
            event("login_failure")
        return JSONResponse(
            status_code=422,
            content={"detail": "Invalid request", "correlation_id": request.state.correlation_id},
        )

    @app.middleware("http")
    async def correlation_id(request: Request, call_next: Callable):
        request.state.correlation_id = str(uuid.uuid4())
        context_token = request_correlation_id.set(request.state.correlation_id)
        try:
            try:
                response = await call_next(request)
            except Exception:
                response = JSONResponse(
                    status_code=500,
                    content={
                        "type": "about:blank",
                        "title": "Internal Server Error",
                        "status": 500,
                        "correlation_id": request.state.correlation_id,
                    },
                )
            response.headers["X-Correlation-ID"] = request.state.correlation_id
            if request.url.path.startswith(
                (
                    f"{settings.api_v1_prefix}/grievance-drafts",
                    f"{settings.api_v1_prefix}/whatsapp/",
                    f"{settings.api_v1_prefix}/grievances",
                )
            ):
                response.headers["Cache-Control"] = "no-store"
                response.headers["Pragma"] = "no-cache"
            return response
        finally:
            request_correlation_id.reset(context_token)

    @app.get(f"{settings.api_v1_prefix}/health/live", tags=["health"])
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(f"{settings.api_v1_prefix}/health/ready", tags=["health"])
    def ready(session: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
        try:
            session.execute(text("SELECT 1"))
            root = Path(__file__).resolve().parents[3]
            config = Config(str(root / "alembic.ini"))
            config.set_main_option("script_location", str(root / "services" / "api" / "alembic"))
            expected = set(ScriptDirectory.from_config(config).get_heads())
            actual = set(session.execute(text("SELECT version_num FROM alembic_version")).scalars())
            if not expected or actual != expected:
                raise ValueError("Database revision mismatch")
        except Exception as exc:
            raise HTTPException(503, "service unavailable") from exc
        return {"status": "ready"}

    return app


app = create_app(cloud=WhatsAppSettings(), gmail=GmailSettings())
