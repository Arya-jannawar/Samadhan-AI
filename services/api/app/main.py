import re
import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.auth import router as auth_router
from app.core.config import settings
from app.core.errors import DomainError, domain_error_handler
from app.core.logging import configure_logging, request_correlation_id
from app.db.session import get_db
from app.services.auth import event


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.add_exception_handler(DomainError, domain_error_handler)
    app.include_router(auth_router, prefix=settings.api_v1_prefix)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        if request.url.path == f"{settings.api_v1_prefix}/auth/register":
            event("registration_failure")
        elif request.url.path == f"{settings.api_v1_prefix}/auth/login":
            event("login_failure")
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"loc": list(error["loc"]), "msg": "Invalid value", "type": error["type"]}
                    for error in exc.errors()
                ]
            },
        )

    @app.middleware("http")
    async def correlation_id(request: Request, call_next: Callable):
        incoming = request.headers.get("X-Correlation-ID", "")
        request.state.correlation_id = (
            incoming if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", incoming) else str(uuid.uuid4())
        )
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
        except Exception as exc:
            raise HTTPException(503, "database unavailable") from exc
        return {"status": "ready"}

    return app


app = create_app()
