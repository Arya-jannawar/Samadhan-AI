"""Administrator-only integration health monitoring and recovery endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.db.session import get_db
from app.models import User
from app.services.authorization import authorize
from app.services.grievance_draft import inaccessible
from app.services.integrations import (
    cancel_failed_job,
    collect_dashboard,
    probe_integration,
    recover_abandoned_jobs,
    retry_failed_job,
)

Db = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(current_user)]

router = APIRouter(prefix="/integrations", tags=["Integrations"])


def _require_admin(db: Session, actor_id: str) -> None:
    if not authorize(db, actor_id, "system.manage_configuration").allowed:
        raise inaccessible()


@router.get("/dashboard")
def dashboard(actor: Actor, db: Db):
    _require_admin(db, actor.id)
    data = collect_dashboard(db)
    db.commit()
    return data


@router.post("/{integration}/probe")
def probe(integration: str, actor: Actor, db: Db):
    _require_admin(db, actor.id)
    return probe_integration(db, actor.id, integration)


@router.post("/recover")
def recover(actor: Actor, db: Db):
    _require_admin(db, actor.id)
    return recover_abandoned_jobs(db, actor.id)


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, actor: Actor, db: Db):
    _require_admin(db, actor.id)
    return retry_failed_job(db, actor.id, job_id)


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, actor: Actor, db: Db):
    _require_admin(db, actor.id)
    return cancel_failed_job(db, actor.id, job_id)
