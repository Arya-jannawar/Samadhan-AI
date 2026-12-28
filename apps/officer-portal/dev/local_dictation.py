"""Authenticated loopback-only Windows dictation. Audio and results stay in RAM."""

import asyncio
import os
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request

from app.api.v1.casework import Actor, Sessions, private
from app.api.v1.voice import check
from app.core.errors import DomainError
from app.services.authorization import authorize
from app.services.voice_provider import ProviderUnavailable, pcm_wav

router = APIRouter(prefix="/voice", dependencies=[Depends(private)])
SLOTS = asyncio.Semaphore(1)
SCRIPT = Path(__file__).with_suffix(".ps1").read_text("utf-8-sig")


@router.post("/local-dictation")
async def dictation(
    language: Literal["en", "hi", "mr"],
    actor: Actor,
    sessions: Sessions,
    request: Request,
    draft: UUID | None = None,
    version: int | None = None,
    consent: Annotated[str | None, Header(alias="X-Audio-Consent")] = None,
):
    if consent != "explicit" or (draft is None) != (version is None):
        raise DomainError("dictation_denied", "Consent and valid context required", 403)

    def permitted():
        with sessions() as db:
            if not authorize(db, actor.id, "grievance.create_own").allowed:
                raise DomainError("dictation_denied", "Access denied", 403)
            if draft is not None:
                check(db, actor.id, draft, version)

    permitted()
    if os.name != "nt" or request.headers.get("content-type") != "audio/wav":
        raise DomainError("dictation_unavailable", "Local WAV dictation unavailable", 415)
    if SLOTS.locked():
        raise DomainError("dictation_busy", "Local dictation busy", 429)
    async with SLOTS:
        pcm = bytearray()
        try:
            async with asyncio.timeout(6):
                async for chunk in request.stream():
                    if len(pcm) + len(chunk) > 960044:
                        raise DomainError("audio_size", "Recording too large", 413)
                    pcm.extend(chunk)
            pcm_wav(pcm)
        except (ProviderUnavailable, TimeoutError):
            raise DomainError("invalid_audio", "Use a short mono PCM recording", 422) from None
        child = await asyncio.create_subprocess_exec(
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            SCRIPT,
            env={**os.environ, "SAMADHAN_DICTATION_LANGUAGE": language},
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            output, _ = await asyncio.wait_for(child.communicate(bytes(pcm)), 12)
        except TimeoutError:
            raise DomainError("dictation_timeout", "Local recognition timed out", 503) from None
        finally:
            pcm.clear()
            if child.returncode is None:
                child.kill()
                await child.wait()
        text = output.decode("utf-8-sig").strip()
        if child.returncode == 3:
            raise DomainError("language_unavailable", "Local speech language unavailable", 422)
        if child.returncode or not text or len(text) > 2000:
            raise DomainError("dictation_unavailable", "No usable local transcript", 422)
        permitted()
        return {"transcript": text, "source": "windows_offline"}
