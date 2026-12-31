"""Unified omnichannel citizen memory view, draft switching, and officer timeline endpoints."""

import os
import threading
import time
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.v1.auth import auth_settings, current_user
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.gmail import GmailSettings
from app.core.whatsapp import WhatsAppSettings
from app.db.session import get_db
from app.models import GrievanceDraft, User
from app.services.chat_intake import ChatIntakeResponse, run_chat_intake
from app.services.grievance_draft import EDITABLE, inaccessible, require_read
from app.services.intent_gate import IntentGateResult, evaluate_intent_gate
from app.services.omnichannel import (
    build_citizen_omnichannel_view,
    build_officer_timeline,
    sync_memory_turn,
)
from app.services.whatsapp_media import parse_location

Db = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(current_user)]

router = APIRouter(prefix="/omnichannel", tags=["Omnichannel"])


@router.get("/capabilities")
def capabilities():
    """Return real backend channel & provider availability (never fabricated)."""
    wa = WhatsAppSettings()
    gm = GmailSettings()
    llm_ok = bool(
        os.environ.get("GROQ_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
    )
    stt_ok = bool(os.environ.get("GROQ_API_KEY"))
    twilio_ok = bool(
        os.environ.get("TWILIO_ACCOUNT_SID") and os.environ.get("TWILIO_AUTH_TOKEN")
    )
    return {
        "chatbot": {"available": True, "llm_configured": llm_ok},
        "voice": {
            "browser_supported": True,
            "stt_configured": stt_ok,
            "twilio_configured": twilio_ok,
        },
        "whatsapp": {
            "enabled": wa.enabled,
            "business_number": wa.business_number if wa.enabled else None,
            "templates_approved": wa.templates_approved,
        },
        "email": {
            "enabled": gm.enabled,
            "mailbox": gm.mailbox if (gm.enabled and gm.mailbox) else None,
        },
        "anonymous": {"available": True},
        "casework": {"available": True},
    }


class LocationConsentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent: Literal["explicit"]
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    accuracy_m: float | None = Field(default=None, ge=0.0)


class LocationConsentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accepted: bool
    broad_latitude: float
    broad_longitude: float
    precision: Literal["broad_1km"]
    inaccurate: bool
    suggested_locality: str | None = None
    suggested_taluka: str | None = None
    suggested_district: str | None = None
    geocode_status: Literal["success", "no_result", "unavailable"]
    attribution: str
    note: str


_GEOCODE_CACHE: dict[tuple[float, float], dict[str, str | None]] = {}
_GEOCODE_LOCK = threading.Lock()
_LAST_GEOCODE_AT = 0.0


def _reverse_geocode_coarsened(broad_lat: float, broad_lon: float) -> dict[str, str | None]:
    """Query OpenStreetMap Nominatim with already-coarsened (~1 km) coordinates."""
    global _LAST_GEOCODE_AT
    key = (broad_lat, broad_lon)
    with _GEOCODE_LOCK:
        if key in _GEOCODE_CACHE:
            cached = _GEOCODE_CACHE[key]
            has_any = any(cached.values())
            return {**cached, "geocode_status": "success" if has_any else "no_result"}
        elapsed = time.monotonic() - _LAST_GEOCODE_AT
        if elapsed < 1.0:
            time.sleep(1.0 - elapsed)
        _LAST_GEOCODE_AT = time.monotonic()

    try:
        resp = httpx.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={
                "format": "jsonv2",
                "lat": f"{broad_lat:.2f}",
                "lon": f"{broad_lon:.2f}",
                "zoom": 14,
                "addressdetails": 1,
            },
            headers={"User-Agent": "Samadhan-AI/1.0 (civic-grievance-intake)"},
            timeout=4.0,
        )
        if resp.status_code != 200:
            return {
                "suggested_locality": None,
                "suggested_taluka": None,
                "suggested_district": None,
                "geocode_status": "unavailable",
            }
        addr = resp.json().get("address") or {}
        locality = (
            addr.get("suburb")
            or addr.get("neighbourhood")
            or addr.get("village")
            or addr.get("town")
            or addr.get("city_district")
            or addr.get("city")
        )
        taluka = addr.get("county") or addr.get("subdistrict")
        district = addr.get("state_district") or addr.get("county") or addr.get("city")
        result = {
            "suggested_locality": str(locality).strip()[:120] if locality else None,
            "suggested_taluka": str(taluka).strip()[:120] if taluka else None,
            "suggested_district": str(district).strip()[:120] if district else None,
        }
        has_any = any(result.values())
        with _GEOCODE_LOCK:
            if len(_GEOCODE_CACHE) >= 512:
                _GEOCODE_CACHE.clear()
            _GEOCODE_CACHE[key] = result
        return {**result, "geocode_status": "success" if has_any else "no_result"}
    except Exception:
        return {
            "suggested_locality": None,
            "suggested_taluka": None,
            "suggested_district": None,
            "geocode_status": "unavailable",
        }


@router.post("/location-consent", response_model=LocationConsentResponse)
def submit_location_consent(payload: LocationConsentRequest, actor: Actor):
    """Validate and coarsen GPS coordinates to ~1.1km precision before reverse geocoding."""
    parsed = parse_location({"latitude": payload.latitude, "longitude": payload.longitude})
    if parsed is None:
        raise DomainError("invalid_location", "Invalid coordinates", 422)
    broad_lat = round(parsed.latitude, 2)
    broad_lon = round(parsed.longitude, 2)
    geo = _reverse_geocode_coarsened(broad_lat, broad_lon)
    return LocationConsentResponse(
        accepted=True,
        broad_latitude=broad_lat,
        broad_longitude=broad_lon,
        precision="broad_1km",
        inaccurate=bool(payload.accuracy_m is not None and payload.accuracy_m > 5000),
        suggested_locality=geo["suggested_locality"],
        suggested_taluka=geo["suggested_taluka"],
        suggested_district=geo["suggested_district"],
        geocode_status=geo["geocode_status"] or "unavailable",
        attribution="© OpenStreetMap contributors",
        note="Approximate user-provided location; not verified proof.",
    )


@router.get("/me")
def my_omnichannel(actor: Actor, db: Db):
    return build_citizen_omnichannel_view(db, actor.id)


@router.post("/drafts/{draft_id}/select")
def select_draft(draft_id: str, actor: Actor, db: Db):
    draft = db.get(GrievanceDraft, draft_id)
    if draft is None or draft.owner_id != actor.id or draft.state not in EDITABLE:
        raise inaccessible()
    require_read(db, actor.id, draft.owner_id)
    mem = sync_memory_turn(
        db,
        actor.id,
        channel="web",
        intent="draft_resumed",
        language=draft.language,
        draft_id=draft.id,
        draft_version=draft.version,
        pending_confirmation=False,
    )
    db.commit()
    return {
        "active_draft_id": mem.active_draft_id,
        "expected_draft_version": mem.expected_draft_version,
    }


@router.get("/grievances/{grievance_id}/timeline")
def grievance_timeline(grievance_id: str, actor: Actor, db: Db):
    return build_officer_timeline(db, actor.id, grievance_id)


class IntentGateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=10000)
    channel: Literal["web", "voice", "whatsapp"] = "web"
    preferred_language: Literal["en", "hi", "mr"] = "en"
    has_active_draft: bool = False


@router.post("/intent-gate", response_model=IntentGateResult)
def intent_gate_check(payload: IntentGateRequest, actor: Actor):
    """Run the shared intent gate before creating a draft or asking grievance follow-ups."""
    return evaluate_intent_gate(
        payload.text,
        preferred_language=payload.preferred_language,
        has_active_draft=payload.has_active_draft,
    )


class ChatIntakeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=10000)
    preferred_language: Literal["en", "hi", "mr"] = "en"
    active_draft_id: str | None = None
    locality: str | None = Field(default=None, max_length=255)
    taluka: str | None = Field(default=None, max_length=255)


@router.post("/chat-intake", response_model=ChatIntakeResponse)
def chat_intake(
    payload: ChatIntakeRequest,
    request: Request,
    actor: Actor,
    db: Db,
    config: Annotated[Settings, Depends(auth_settings)],
):
    """Run ordered chat intake: intent gate, draft/clarification, Category Master, RAG, summary."""
    with Session(bind=db.get_bind(), expire_on_commit=False) as owned:
        return run_chat_intake(
            owned,
            actor_id=actor.id,
            text=payload.text,
            preferred_language=payload.preferred_language,
            active_draft_id=payload.active_draft_id,
            locality=payload.locality,
            taluka=payload.taluka,
            settings=config,
            correlation_id=getattr(request.state, "correlation_id", None),
        )
