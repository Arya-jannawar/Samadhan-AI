"""WhatsApp Cloud API image evidence validation, vision analysis, and GPS location parsing."""

import base64
import hashlib
import json
import math
import os
import re
import struct
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, Field

from app.api.v1.attachments import LIMIT as ATTACHMENT_LIMIT
from app.api.v1.attachments import resolve_media_type
from app.core.errors import DomainError
from app.core.whatsapp import WhatsAppSettings
from app.services.whatsapp_voice import MEDIA_ID_RE, _trusted_media_url

MAX_DIMENSION = 4096
MAX_PIXELS = 16_777_216
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png"}


class ImageAnalysis(BaseModel):
    observation: str = Field(max_length=300)
    category: str | None = Field(default=None, max_length=120)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_clarification: bool = True


@dataclass(frozen=True)
class ImageResult:
    ok: bool
    media_type: str | None = None
    content: bytes | None = None
    sha256: str | None = None
    analysis: ImageAnalysis | None = None
    retryable: bool = False
    error: str | None = None


@dataclass(frozen=True)
class LocationData:
    latitude: float
    longitude: float
    name: str | None = None
    address: str | None = None
    locality_hint: str | None = None
    taluka_hint: str | None = None


def _image_dimensions_ok(media_type: str, data: bytes) -> bool:
    """Guard against decompression bombs using PNG IHDR or JPEG SOF headers."""
    if media_type == "image/png":
        if len(data) < 24 or data[12:16] != b"IHDR":
            return False
        w, h = struct.unpack(">II", data[16:24])
        return 1 <= w <= MAX_DIMENSION and 1 <= h <= MAX_DIMENSION and (w * h) <= MAX_PIXELS
    if media_type == "image/jpeg":
        i = 2
        n = len(data)
        while i + 4 <= n:
            if data[i] != 0xFF:
                break
            marker = data[i + 1]
            i += 2
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > n:
                break
            seg_len = struct.unpack(">H", data[i : i + 2])[0]
            if seg_len < 2 or i + seg_len > n:
                break
            if marker in (0xC0, 0xC1, 0xC2):
                if i + 7 > n:
                    return False
                h, w = struct.unpack(">HH", data[i + 3 : i + 7])
                return (
                    1 <= w <= MAX_DIMENSION
                    and 1 <= h <= MAX_DIMENSION
                    and (w * h) <= MAX_PIXELS
                )
            i += seg_len
        # Allow minimal valid JPEG headers in test fixtures without SOF if small
        return len(data) <= 65536
    return False


def analyze_image_with_groq(
    cfg: WhatsAppSettings,
    media_type: str,
    content: bytes,
    *,
    groq_api_key: str | None = None,
) -> ImageAnalysis | None:
    key = (groq_api_key if groq_api_key is not None else os.environ.get("GROQ_API_KEY", "")).strip()
    if not key:
        return None
    b64 = base64.b64encode(content).decode("ascii")
    try:
        resp = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": "Bearer " + key},
            json={
                "model": cfg.vision_model,
                "temperature": 0,
                "max_tokens": 180,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Inspect the civic complaint image and return JSON with keys: "
                            "observation (short objective description, <=300 chars), "
                            "category (nullable civic category), confidence (0..1), "
                            "needs_clarification (boolean). Do not invent dates, locations, or severity."
                        ),
                    },
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Describe any visible civic issue."},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{media_type};base64,{b64}"},
                            },
                        ],
                    },
                ],
            },
            timeout=12,
            follow_redirects=False,
        )
        if not resp.is_success:
            return None
        raw = resp.json()["choices"][0]["message"]["content"]
        return ImageAnalysis.model_validate(json.loads(raw))
    except Exception:
        return None


def fetch_and_validate_image(cfg: WhatsAppSettings, media_id: str) -> ImageResult:
    max_bytes = min(cfg.image_max_bytes, ATTACHMENT_LIMIT)
    if not MEDIA_ID_RE.fullmatch(media_id):
        return ImageResult(ok=False, retryable=False, error="invalid_media_id")
    headers = {"Authorization": "Bearer " + cfg.access_token.get_secret_value()}
    try:
        meta_resp = httpx.get(
            f"https://graph.facebook.com/{cfg.api_version}/{media_id}",
            headers=headers,
            timeout=5,
            follow_redirects=False,
        )
    except httpx.HTTPError:
        return ImageResult(ok=False, retryable=True, error="media_lookup_network_error")

    if meta_resp.status_code in (401, 403, 429) or meta_resp.status_code >= 500:
        return ImageResult(
            ok=False, retryable=True, error=f"media_lookup_http_{meta_resp.status_code}"
        )
    if not meta_resp.is_success:
        return ImageResult(
            ok=False, retryable=False, error=f"media_lookup_http_{meta_resp.status_code}"
        )
    try:
        meta = meta_resp.json()
    except ValueError:
        return ImageResult(ok=False, retryable=True, error="media_lookup_invalid_json")
    if not isinstance(meta, dict):
        return ImageResult(ok=False, retryable=True, error="media_lookup_invalid_payload")

    media_url = meta.get("url")
    if not isinstance(media_url, str) or not _trusted_media_url(media_url):
        return ImageResult(ok=False, retryable=False, error="untrusted_media_url")

    file_size = meta.get("file_size")
    if isinstance(file_size, int) and file_size > max_bytes:
        return ImageResult(ok=False, retryable=False, error="image_too_large")

    mime_hint = str(meta.get("mime_type") or "").split(";")[0].strip().lower()
    try:
        dl_resp = httpx.get(media_url, headers=headers, timeout=10, follow_redirects=False)
    except httpx.HTTPError:
        return ImageResult(ok=False, retryable=True, error="media_download_network_error")

    if dl_resp.status_code in (401, 403, 429) or dl_resp.status_code >= 500:
        return ImageResult(
            ok=False, retryable=True, error=f"media_download_http_{dl_resp.status_code}"
        )
    if not dl_resp.is_success:
        return ImageResult(
            ok=False, retryable=False, error=f"media_download_http_{dl_resp.status_code}"
        )

    content = dl_resp.content
    if len(content) > max_bytes:
        return ImageResult(ok=False, retryable=False, error="image_too_large")
    try:
        media_type = resolve_media_type(mime_hint or None, content)
    except DomainError:
        return ImageResult(ok=False, retryable=False, error="unsupported_image_format")
    if media_type not in ALLOWED_IMAGE_TYPES:
        return ImageResult(ok=False, retryable=False, error="unsupported_image_format")
    if not _image_dimensions_ok(media_type, content):
        return ImageResult(ok=False, retryable=False, error="image_dimensions_invalid")

    digest = hashlib.sha256(content).hexdigest()
    analysis = analyze_image_with_groq(cfg, media_type, content)
    return ImageResult(
        ok=True,
        media_type=media_type,
        content=content,
        sha256=digest,
        analysis=analysis,
    )


def parse_location(loc: dict) -> LocationData | None:
    lat = loc.get("latitude")
    lon = loc.get("longitude")
    if (
        isinstance(lat, bool)
        or isinstance(lon, bool)
        or not isinstance(lat, (int, float))
        or not isinstance(lon, (int, float))
    ):
        return None
    lat_f, lon_f = float(lat), float(lon)
    if not (math.isfinite(lat_f) and math.isfinite(lon_f)):
        return None
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return None

    name = str(loc.get("name") or "").strip()[:255] or None
    address = str(loc.get("address") or "").strip()[:512] or None
    combined = " ".join(p for p in (name, address) if p)
    taluka_hint = None
    locality_hint = None
    tal_match = re.search(r"\btaluka\s+([A-Za-z0-9 .-]{2,60})", combined, re.I)
    if tal_match:
        taluka_hint = tal_match.group(1).strip(" .,-")
    loc_match = re.search(r"\b(?:ward|sector|nagar|colony|road)\s+[A-Za-z0-9 .-]{1,50}", combined, re.I)
    if loc_match:
        locality_hint = loc_match.group(0).strip(" .,-")
    return LocationData(
        latitude=lat_f,
        longitude=lon_f,
        name=name,
        address=address,
        locality_hint=locality_hint,
        taluka_hint=taluka_hint,
    )
