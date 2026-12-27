"""Loopback-only citizen development composition. Start explicitly with uvicorn --factory."""
from sqlalchemy.engine import make_url

from app.api.v1 import workflows
from app.core.config import settings
from app.db.session import SessionLocal
from app.main import create_app
from app.workflow.runtime import WorkflowRuntime
from app.workflow.tools import Tools


def create_citizen_lab():
    if make_url(settings.database_url).get_backend_name() != "sqlite" or not settings.auth_enabled:
        raise RuntimeError("Configure an authenticated disposable SQLite lab")
    app = create_app()
    runtime = WorkflowRuntime(Tools(SessionLocal, settings))
    app.dependency_overrides[workflows.runtime] = lambda: runtime
    app.include_router(workflows.router, prefix=settings.api_v1_prefix)
    return app
