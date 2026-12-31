"""Unregistered transcription interface. The lab must bind a trusted approved audio fixture."""

import os
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Header, Request

from app.api.v1.casework import Actor, Sessions, private
from app.core.errors import DomainError
from app.models import GrievanceDraft
from app.services.audit import AuditInput, append_audit
from app.services.grievance_draft import EDITABLE, require_read
from app.services.privacy import load_category_policy
from app.services.voice_provider import ProviderUnavailable, pcm_wav

router = APIRouter(prefix="/voice", dependencies=[Depends(private)])


def check(db, actor, draft, version):
    row = db.get(GrievanceDraft, str(draft))
    if row is None:
        raise DomainError("voice_unavailable", "Voice intake unavailable", 404)
    require_read(db, actor, row.owner_id)
    policy, _ = load_category_policy(db, row.proposed_category_id)
    if (
        row.version != version
        or row.state not in EDITABLE
        or row.human_review_required is not False
        or row.classification_state != "classified"
        or not policy.external_processing_allowed
        or policy.human_review_required
    ):
        raise DomainError("voice_withheld", "Use text intake or request human review", 403)


@router.get("/drafts/{draft}/eligibility")
def eligibility(draft: UUID, version: int, actor: Actor, sessions: Sessions, request: Request):
    with sessions() as db:
        check(db, actor.id, draft, version)
    provider = getattr(request.app.state, "voice_provider", None)
    return {
        "fixture_only": bool(
            provider
            and provider.available
            and getattr(request.app.state, "approved_voice_fixture", None)
        )
    }


@router.post("/drafts/{draft}/transcript")
async def transcript(
    draft: UUID,
    version: int,
    language: Literal["en", "hi", "mr"],
    actor: Actor,
    sessions: Sessions,
    request: Request,
    consent: Annotated[str | None, Header(alias="X-Audio-Consent")] = None,
):
    if consent != "explicit":
        raise DomainError("consent_required", "Audio processing consent required", 403)
    with sessions() as db:
        check(db, actor.id, draft, version)
    fixture = getattr(request.app.state, "approved_voice_fixture", None)
    provider = getattr(request.app.state, "voice_provider", None)
    if fixture is None or provider is None or not provider.available:
        raise DomainError("voice_disabled", "Use text intake", 503)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 2880044:
            raise DomainError("audio_size", "Recording too large", 413)
        data.extend(chunk)
    try:
        audio = bytes(data)
        pcm_wav(audio)
        if audio != fixture:
            raise DomainError("voice_withheld", "Use text intake", 403)
        with sessions.begin() as db:
            check(db, actor.id, draft, version)
            append_audit(
                db,
                AuditInput(
                    "HUMAN",
                    actor.id,
                    "voice.fixture_transcription",
                    "grievance_draft",
                    str(draft),
                    "allowed",
                    "reviewed_fixture",
                    request.state.correlation_id,
                ),
            )
        result = provider.transcribe_fixture(audio, language, consent=True, eligible_audio=fixture)
        with sessions() as db:
            check(db, actor.id, draft, version)
        return {
            "transcript": result,
            "source": provider.source,
        }
    except ProviderUnavailable as exc:
        raise DomainError("voice_unavailable", "Voice intake unavailable", 422) from exc


@router.post("/transcribe")
async def transcribe_browser_audio(
    actor: Actor,
    request: Request,
    language: Literal["en", "hi", "mr"] = "en",
    consent: Annotated[str | None, Header(alias="X-Audio-Consent")] = None,
):
    """Transcribe browser-recorded audio via Groq Whisper when configured; otherwise fallback to text."""
    if consent != "explicit":
        raise DomainError("consent_required", "Audio processing consent required", 403)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 10 * 1024 * 1024:
            raise DomainError("audio_size", "Recording too large (max 10 MB)", 413)
        data.extend(chunk)
    raw = bytes(data)
    if not raw:
        raise DomainError("audio_empty", "Empty audio recording", 400)

    content_type = (request.headers.get("content-type") or "audio/webm").split(";")[0].strip()
    ext = "wav" if "wav" in content_type else "ogg" if "ogg" in content_type else "webm"

    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not groq_key:
        return {"transcript": "", "provider": "none", "fallback_to_text": True}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {groq_key}"},
                data={"model": "whisper-large-v3-turbo", "language": language},
                files={"file": (f"recording.{ext}", raw, content_type)},
            )
        if resp.status_code == 200:
            text = (resp.json().get("text") or "").strip()
            return {"transcript": text, "provider": "groq_whisper", "fallback_to_text": not bool(text)}
        return {"transcript": "", "provider": "groq_whisper", "fallback_to_text": True}
    except Exception:
        return {"transcript": "", "provider": "groq_whisper", "fallback_to_text": True}
