import uuid
from collections.abc import Callable

from fastapi import FastAPI, Request
from fastapi import HTTPException
from sqlalchemy import text

from app.core.config import settings
from app.core.errors import DomainError, domain_error_handler
from app.db.session import get_db


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.add_exception_handler(DomainError, domain_error_handler)

    @app.middleware("http")
    async def correlation_id(request: Request, call_next: Callable):
        request.state.correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = request.state.correlation_id
        return response

    @app.get(f"{settings.api_v1_prefix}/health/live", tags=["health"])
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(f"{settings.api_v1_prefix}/health/ready", tags=["health"])
    def ready() -> dict[str, str]:
        generator = get_db()
        session = next(generator)
        try:
            session.execute(text("SELECT 1"))
        except Exception as exc:
            raise HTTPException(503, "database unavailable") from exc
        finally:
            generator.close()
        return {"status": "ready"}
    return app


app = create_app()
