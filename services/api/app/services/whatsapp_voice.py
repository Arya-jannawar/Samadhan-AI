"""WhatsApp Cloud API voice note retrieval, validation, and speech-to-text."""

import os
import re
import tempfile
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from app.core.whatsapp import WhatsAppSettings
from app.services.voice_provider import AUDIO_MODEL

MEDIA_ID_RE = re.compile(r"^[0-9A-Za-z_-]{1,128}$")
ALLOWED_MEDIA_HOST_SUFFIXES = (
    ".fbcdn.net",
    ".fbsbx.com",
    ".whatsapp.net",
    ".whatsapp.com",
    ".facebook.com",
)
MIN_AUDIO_BYTES = 64


@dataclass(frozen=True)
class VoiceResult:
    ok: bool
    text: str | None = None
    retryable: bool = False
    error: str | None = None
    latency_ms: int = 0


def detect_audio_format(data: bytes, max_bytes: int) -> tuple[str, str] | None:
    """Validate actual audio magic bytes and size bounds; return (ext, mime) or None."""
    if not MIN_AUDIO_BYTES <= len(data) <= max_bytes:
        return None
    if data.startswith(b"OggS"):
        return ".ogg", "audio/ogg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav", "audio/wav"
    if data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return ".mp3", "audio/mpeg"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return ".m4a", "audio/mp4"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return ".webm", "audio/webm"
    if data.startswith(b"fLaC"):
        return ".flac", "audio/flac"
    return None


def _trusted_media_url(raw_url: str) -> bool:
    try:
        parsed = urlparse(raw_url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and any(
        host == s.lstrip(".") or host.endswith(s) for s in ALLOWED_MEDIA_HOST_SUFFIXES
    )


def fetch_whatsapp_media(cfg: WhatsAppSettings, media_id: str) -> tuple[bytes | None, bool, str | None]:
    """Retrieve audio bytes from Meta Graph API using a verified media_id."""
    if not MEDIA_ID_RE.fullmatch(media_id):
        return None, False, "invalid_media_id"
    headers = {"Authorization": "Bearer " + cfg.access_token.get_secret_value()}
    try:
        meta_resp = httpx.get(
            f"https://graph.facebook.com/{cfg.api_version}/{media_id}",
            headers=headers,
            timeout=5,
            follow_redirects=False,
        )
    except httpx.HTTPError:
        return None, True, "media_lookup_network_error"

    if meta_resp.status_code in (401, 403, 429) or meta_resp.status_code >= 500:
        return None, True, f"media_lookup_http_{meta_resp.status_code}"
    if not meta_resp.is_success:
        return None, False, f"media_lookup_http_{meta_resp.status_code}"

    try:
        meta = meta_resp.json()
    except ValueError:
        return None, True, "media_lookup_invalid_json"
    if not isinstance(meta, dict):
        return None, True, "media_lookup_invalid_payload"

    media_url = meta.get("url")
    if not isinstance(media_url, str) or not _trusted_media_url(media_url):
        return None, False, "untrusted_media_url"

    file_size = meta.get("file_size")
    if isinstance(file_size, int) and file_size > cfg.voice_max_bytes:
        return None, False, "audio_too_large"

    mime_type = str(meta.get("mime_type") or "").split(";")[0].strip().lower()
    if mime_type and not mime_type.startswith("audio/"):
        return None, False, "unsupported_audio_format"

    try:
        dl_resp = httpx.get(
            media_url,
            headers=headers,
            timeout=10,
            follow_redirects=False,
        )
    except httpx.HTTPError:
        return None, True, "media_download_network_error"

    if dl_resp.status_code in (401, 403, 404, 429) or dl_resp.status_code >= 500:
        # 404/410 can indicate expired media URL; 404 is treated non-retryable after lookup
        retryable = dl_resp.status_code in (401, 403, 429) or dl_resp.status_code >= 500
        return None, retryable, f"media_download_http_{dl_resp.status_code}"
    if not dl_resp.is_success:
        return None, False, f"media_download_http_{dl_resp.status_code}"

    data = dl_resp.content
    if len(data) > cfg.voice_max_bytes:
        return None, False, "audio_too_large"
    if len(data) < MIN_AUDIO_BYTES:
        return None, False, "audio_empty"
    return data, False, None


def transcribe_audio_bytes(
    data: bytes,
    ext: str,
    mime: str,
    *,
    language_hint: str | None = None,
    groq_api_key: str | None = None,
) -> VoiceResult:
    """Transcribe validated audio bytes via Groq Whisper Large V3 Turbo using a cleaned temp file."""
    key = (groq_api_key if groq_api_key is not None else os.environ.get("GROQ_API_KEY", "")).strip()
    if not key:
        return VoiceResult(ok=False, retryable=False, error="stt_unconfigured")

    started = time.monotonic()
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(prefix="samadhan_wa_", suffix=ext, delete=False) as tmp:
            tmp.write(data)
            tmp_path = tmp.name

        form_data = {"model": AUDIO_MODEL, "temperature": "0", "response_format": "json"}
        if language_hint in ("en", "hi", "mr"):
            form_data["language"] = language_hint

        with open(tmp_path, "rb") as audio_fh:
            response = httpx.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": "Bearer " + key},
                files={"file": (f"voice{ext}", audio_fh, mime)},
                data=form_data,
                timeout=15,
                follow_redirects=False,
            )
    except httpx.HTTPError:
        return VoiceResult(
            ok=False,
            retryable=True,
            error="stt_network_error",
            latency_ms=int((time.monotonic() - started) * 1000),
        )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    elapsed = int((time.monotonic() - started) * 1000)
    if response.status_code in (429,) or response.status_code >= 500:
        return VoiceResult(
            ok=False, retryable=True, error=f"stt_http_{response.status_code}", latency_ms=elapsed
        )
    if not response.is_success:
        return VoiceResult(
            ok=False, retryable=False, error=f"stt_http_{response.status_code}", latency_ms=elapsed
        )
    try:
        payload = response.json()
    except ValueError:
        return VoiceResult(ok=False, retryable=True, error="stt_invalid_json", latency_ms=elapsed)

    transcript = payload.get("text") if isinstance(payload, dict) else None
    if not isinstance(transcript, str) or not transcript.strip():
        return VoiceResult(ok=False, retryable=False, error="stt_empty_transcript", latency_ms=elapsed)
    cleaned = " ".join(transcript.split())
    if len(cleaned) > 10000:
        cleaned = cleaned[:10000]
    return VoiceResult(ok=True, text=cleaned, latency_ms=elapsed)


def process_voice_note(
    cfg: WhatsAppSettings,
    media_id: str,
    *,
    language_hint: str | None = None,
    groq_api_key: str | None = None,
) -> VoiceResult:
    """Download, validate, and transcribe a WhatsApp voice note."""
    if not cfg.voice_enabled:
        return VoiceResult(ok=False, retryable=False, error="voice_disabled")
    data, retryable, err = fetch_whatsapp_media(cfg, media_id)
    if data is None:
        return VoiceResult(ok=False, retryable=retryable, error=err)
    fmt = detect_audio_format(data, cfg.voice_max_bytes)
    if fmt is None:
        return VoiceResult(ok=False, retryable=False, error="unsupported_audio_format")
    ext, mime = fmt
    return transcribe_audio_bytes(
        data, ext, mime, language_hint=language_hint, groq_api_key=groq_api_key
    )
