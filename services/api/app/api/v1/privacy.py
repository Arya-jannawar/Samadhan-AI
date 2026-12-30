"""Anonymous submission, privacy-aware officer views, and authorized identity disclosure."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.core.config import settings
from app.db.session import get_db
from app.models import User
from app.schemas.grievance_draft import Language
from app.services.privacy_protection import (
    create_anonymous_grievance,
    dispute_anonymous_grievance,
    get_officer_privacy_view,
    request_identity_disclosure,
    track_anonymous_grievance,
)

Db = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(current_user)]

router = APIRouter(prefix="/privacy", tags=["Privacy & Anonymous"])


class AnonymousSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    complaint_text: str = Field(min_length=5, max_length=10000)
    locality: str | None = Field(default=None, max_length=255)
    taluka: str | None = Field(default=None, max_length=255)
    language: Language = "en"
    category_id: str | None = Field(default=None, max_length=36)


class AnonymousTrackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(min_length=6, max_length=64)
    tracking_token: str = Field(min_length=12, max_length=128)


class AnonymousDisputeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(min_length=6, max_length=64)
    tracking_token: str = Field(min_length=12, max_length=128)
    reason: str = Field(min_length=5, max_length=2000)


class DisclosureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: str = Field(min_length=5, max_length=255)


@router.post("/anonymous/submit")
def anonymous_submit(payload: AnonymousSubmitRequest, db: Db):
    return create_anonymous_grievance(
        db,
        complaint_text=payload.complaint_text,
        locality=payload.locality,
        taluka=payload.taluka,
        language=payload.language,
        category_id=payload.category_id,
        config=settings,
    )


@router.post("/anonymous/track")
def anonymous_track(payload: AnonymousTrackRequest, db: Db):
    return track_anonymous_grievance(
        db, reference=payload.reference, tracking_token=payload.tracking_token, config=settings
    )


@router.post("/anonymous/dispute")
def anonymous_dispute(payload: AnonymousDisputeRequest, db: Db):
    return dispute_anonymous_grievance(
        db,
        reference=payload.reference,
        tracking_token=payload.tracking_token,
        reason=payload.reason,
        config=settings,
    )


@router.get("/grievances/{grievance_id}/officer-view")
def officer_privacy_view(grievance_id: str, actor: Actor, db: Db):
    return get_officer_privacy_view(db, actor.id, grievance_id)


@router.post("/grievances/{grievance_id}/disclose")
def disclose_identity(grievance_id: str, payload: DisclosureRequest, actor: Actor, db: Db):
    return request_identity_disclosure(db, actor.id, grievance_id, payload.purpose)
