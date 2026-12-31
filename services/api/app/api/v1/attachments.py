"""Lab-only evidence uploads. Content is stored privately and never sent to a model."""

import base64
import binascii
from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.v1.auth import current_user
from app.core.errors import DomainError
from app.db.session import get_db
from app.models import DraftAttachment, GrievanceDraft, User
from app.rag.safety import staff_scope
from app.schemas.grievance_draft import DraftView
from app.services.audit import AuditInput, append_audit
from app.services.grievance_draft import EDITABLE, get_draft, inaccessible, require_read
from app.services.grievance_registration import owned
from app.services.protected_mutation import execute_protected_mutation

router = APIRouter(prefix="/supporting-files", tags=["local supporting files"])
Actor = Annotated[User, Depends(current_user)]
Database = Annotated[Session, Depends(get_db)]
LIMIT = 2 * 1024 * 1024
FORMATS = {
    "application/pdf": (b"%PDF-", "supporting-file.pdf"),
    "image/jpeg": (b"\xff\xd8\xff", "supporting-file.jpg"),
    "image/png": (b"\x89PNG\r\n\x1a\n", "supporting-file.png"),
}
MIME_ALIASES = {
    "image/jpg": "image/jpeg",
    "image/pjpeg": "image/jpeg",
    "image/x-png": "image/png",
    "application/x-pdf": "application/pdf",
}


def resolve_media_type(header: str | None, content: bytes) -> str:
    raw = (header or "").split(";", 1)[0].strip().lower()
    candidate = MIME_ALIASES.get(raw, raw)
    if candidate in FORMATS and content.startswith(FORMATS[candidate][0]):
        return candidate
    for media_type, (magic, _) in FORMATS.items():
        if content.startswith(magic):
            return media_type
    raise DomainError("file_format", "Choose a PDF, PNG or JPEG file", 415)


class FileInfo(BaseModel):
    name: str
    size: int


def metadata(db: Session, draft_id: str) -> FileInfo | None:
    row = db.execute(
        select(DraftAttachment.media_type, func.length(DraftAttachment.content))
        .where(DraftAttachment.draft_id == draft_id)
    ).one_or_none()
    return FileInfo(name=FORMATS[row[0]][1], size=row[1]) if row else None


def download(
    db: Session, draft_id: str, actor_id: str, *, target_type: str, target_id: str
) -> Response:
    row = db.get(DraftAttachment, draft_id)
    if row is None:
        raise inaccessible()
    response = Response(
        row.content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{FORMATS[row.media_type][1]}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
    append_audit(db, AuditInput(
        "HUMAN", actor_id, "attachment.download", target_type, target_id,
        "allowed", "private_file_released",
    ))
    db.commit()
    return response


@router.get("/drafts/{draft_id}", response_model=FileInfo | None)
def draft_info(draft_id: UUID, actor: Actor, db: Database):
    get_draft(db, actor.id, str(draft_id))
    return metadata(db, str(draft_id))


@router.get("/drafts/{draft_id}/download")
def draft_download(draft_id: UUID, actor: Actor, db: Database):
    get_draft(db, actor.id, str(draft_id))
    return download(db, str(draft_id), actor.id, target_type="grievance_draft", target_id=str(draft_id))


def store(bind, actor_id, draft_id, version, media_type, content):
    def load(db):
        row = db.get(GrievanceDraft, draft_id)
        if row is None:
            raise inaccessible()
        require_read(db, actor_id, row.owner_id)
        return row

    def mutate(db, row):
        updated = db.execute(
            update(GrievanceDraft)
            .where(
                GrievanceDraft.id == row.id,
                GrievanceDraft.version == version,
                GrievanceDraft.state.in_(EDITABLE),
            )
            .values(version=version + 1, updated_at=datetime.now(UTC))
            .returning(GrievanceDraft)
        ).scalar_one_or_none()
        if updated is None:
            raise DomainError("draft_conflict", "Draft state or version conflict", 409)
        if content is None:
            existing = db.get(DraftAttachment, row.id)
            if existing:
                db.delete(existing)
        else:
            db.merge(DraftAttachment(draft_id=row.id, media_type=media_type, content=content))
        return DraftView.model_validate(updated)

    with Session(bind=bind) as db:
        return execute_protected_mutation(
            db, actor_id=actor_id, permission="grievance.create_own",
            load_resource=load, check_resource=lambda db, row: row.owner_id == actor_id,
            mutate=mutate, target_type="grievance_draft",
        )


@router.put("/drafts/{draft_id}", response_model=DraftView)
async def upload(
    draft_id: UUID, version: Annotated[int, Query(ge=1)], request: Request, actor: Actor, db: Database
):
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > LIMIT:
            raise DomainError("file_size", "File exceeds 2 MiB", 413)
        content.extend(chunk)
    if not content:
        raise DomainError("file_format", "Choose a PDF, PNG or JPEG file", 415)
    media_type = resolve_media_type(request.headers.get("Content-Type"), bytes(content))
    return await run_in_threadpool(
        store, db.get_bind(), actor.id, str(draft_id), version, media_type, bytes(content)
    )


@router.delete("/drafts/{draft_id}", response_model=DraftView)
def remove(draft_id: UUID, version: Annotated[int, Query(ge=1)], actor: Actor, db: Database):
    return store(db.get_bind(), actor.id, str(draft_id), version, None, None)


def case_source(db: Session, actor_id: str, case_id: UUID, staff: bool) -> str:
    if staff:
        return str(staff_scope(db, actor_id, case_id).draft_id)
    return owned(db, actor_id, str(case_id)).source_draft_id


@router.get("/cases/{case_id}", response_model=FileInfo | None)
def case_info(case_id: UUID, actor: Actor, db: Database, staff: bool = False):
    return metadata(db, case_source(db, actor.id, case_id, staff))


@router.get("/cases/{case_id}/download")
def case_download(case_id: UUID, actor: Actor, db: Database, staff: bool = False):
    source = case_source(db, actor.id, case_id, staff)
    return download(db, source, actor.id, target_type="grievance", target_id=str(case_id))


class CitizenBeforePhotoInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    media: Literal["image/png", "image/jpeg"]
    data: str = Field(min_length=1, max_length=4 * ((LIMIT + 2) // 3))
    captured_at: AwareDatetime | None = None
    capture_source: Literal["camera", "upload"] = "upload"
    location_status: Literal["consented", "reused", "declined", "unavailable"] = "unavailable"
    coarse_locality: str | None = Field(default=None, min_length=1, max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=100000)


class CitizenBeforePhotoView(BaseModel):
    id: str
    media_type: str
    sha256: str
    captured_at: datetime | None
    capture_source: str
    location_status: str
    coarse_locality: str | None
    coarse_latitude: float | None
    coarse_longitude: float | None
    created_at: datetime


class CitizenCaseBeforePhotoStatus(BaseModel):
    evidence: CitizenBeforePhotoView | None
    before_requested: bool


def _citizen_evidence_view(row) -> CitizenBeforePhotoView:
    return CitizenBeforePhotoView(
        id=row.id,
        media_type=row.media_type,
        sha256=row.sha256,
        captured_at=row.captured_at,
        capture_source=row.capture_source,
        location_status=row.location_status,
        coarse_locality=row.coarse_locality,
        coarse_latitude=row.coarse_latitude,
        coarse_longitude=row.coarse_longitude,
        created_at=row.created_at,
    )


def _decode_citizen_photo(payload: CitizenBeforePhotoInput) -> tuple[str, bytes]:
    try:
        raw = base64.b64decode(payload.data, validate=True)
    except (ValueError, binascii.Error):
        raise DomainError("photo_encoding", "Invalid photo encoding", 422) from None
    if not raw:
        raise DomainError("file_format", "Choose a PNG or JPEG file", 415)
    if len(raw) > LIMIT:
        raise DomainError("file_size", "File exceeds 2 MiB", 413)
    media_type = resolve_media_type(payload.media, raw)
    if media_type not in ("image/jpeg", "image/png"):
        raise DomainError("file_format", "Choose a PNG or JPEG file", 415)
    return media_type, raw


def _build_evidence_row(
    *,
    grievance_id: str | None,
    draft_id: str | None,
    actor_id: str,
    payload: CitizenBeforePhotoInput,
    media_type: str,
    raw: bytes,
    audit_id: str | None,
):
    from app.models.field_review import GrievanceEvidence

    has_coords = (
        payload.location_status in ("consented", "reused")
        and payload.latitude is not None
        and payload.longitude is not None
    )
    coarse_lat = round(payload.latitude, 2) if has_coords else None
    coarse_lon = round(payload.longitude, 2) if has_coords else None
    return GrievanceEvidence(
        grievance_id=grievance_id,
        draft_id=draft_id,
        side="before",
        uploaded_by_id=actor_id,
        media_type=media_type,
        content=raw,
        sha256=sha256(raw).hexdigest(),
        captured_at=payload.captured_at,
        capture_source=payload.capture_source,
        location_status=payload.location_status if has_coords or payload.location_status in ("declined", "unavailable") else "unavailable",
        coarse_locality=payload.coarse_locality,
        coarse_latitude=coarse_lat,
        coarse_longitude=coarse_lon,
        precise_latitude=payload.latitude if has_coords else None,
        precise_longitude=payload.longitude if has_coords else None,
        accuracy_m=payload.accuracy_m if has_coords else None,
        audit_id=audit_id,
        created_at=datetime.now(UTC),
    )


@router.get("/drafts/{draft_id}/before-photo", response_model=CitizenBeforePhotoView | None)
def draft_before_photo_info(draft_id: UUID, actor: Actor, db: Database):
    from app.models.field_review import GrievanceEvidence

    get_draft(db, actor.id, str(draft_id))
    row = db.scalar(
        select(GrievanceEvidence)
        .where(GrievanceEvidence.draft_id == str(draft_id), GrievanceEvidence.side == "before")
        .order_by(GrievanceEvidence.created_at.desc())
        .limit(1)
    )
    return _citizen_evidence_view(row) if row else None


@router.post("/drafts/{draft_id}/before-photo", response_model=CitizenBeforePhotoView, status_code=201)
def upload_draft_before_photo(
    draft_id: UUID, payload: CitizenBeforePhotoInput, actor: Actor, db: Database
):
    from app.models.field_review import GrievanceEvidence

    draft_row = get_draft(db, actor.id, str(draft_id))
    if draft_row.state not in EDITABLE:
        raise DomainError("draft_conflict", "Draft is no longer editable", 409)
    media_type, raw = _decode_citizen_photo(payload)
    audit = append_audit(
        db,
        AuditInput(
            "HUMAN",
            actor.id,
            "citizen.before_photo_uploaded",
            "grievance_draft",
            str(draft_id),
            "succeeded",
            f"location_{payload.location_status}",
        ),
    )
    for old in db.scalars(
        select(GrievanceEvidence).where(
            GrievanceEvidence.draft_id == str(draft_id),
            GrievanceEvidence.side == "before",
            GrievanceEvidence.grievance_id.is_(None),
        )
    ):
        db.delete(old)
    row = _build_evidence_row(
        grievance_id=None,
        draft_id=str(draft_id),
        actor_id=actor.id,
        payload=payload,
        media_type=media_type,
        raw=raw,
        audit_id=audit.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _citizen_evidence_view(row)


@router.get("/cases/{case_id}/before-photo", response_model=CitizenCaseBeforePhotoStatus)
def case_before_photo_info(case_id: UUID, actor: Actor, db: Database):
    from app.models import AuditEvent
    from app.models.field_review import GrievanceEvidence

    g = owned(db, actor.id, str(case_id))
    row = db.scalar(
        select(GrievanceEvidence)
        .where(
            GrievanceEvidence.side == "before",
            (GrievanceEvidence.grievance_id == g.id)
            | ((GrievanceEvidence.draft_id == g.source_draft_id) if g.source_draft_id else False),
        )
        .order_by(GrievanceEvidence.created_at.desc())
        .limit(1)
    )
    requested = (
        db.scalar(
            select(AuditEvent.id)
            .where(
                AuditEvent.target_id == g.id,
                AuditEvent.action == "case.before_photo_requested",
            )
            .limit(1)
        )
        is not None
    )
    return CitizenCaseBeforePhotoStatus(
        evidence=_citizen_evidence_view(row) if row else None,
        before_requested=requested,
    )


@router.post("/cases/{case_id}/before-photo", response_model=CitizenBeforePhotoView, status_code=201)
def upload_case_before_photo(
    case_id: UUID, payload: CitizenBeforePhotoInput, actor: Actor, db: Database
):
    from app.models.field_review import GrievanceEvidence

    g = owned(db, actor.id, str(case_id))
    existing = db.scalar(
        select(GrievanceEvidence.id)
        .where(GrievanceEvidence.grievance_id == g.id, GrievanceEvidence.side == "before")
        .limit(1)
    )
    if existing is not None:
        raise DomainError("before_photo_exists", "Original before photo is already preserved", 409)
    media_type, raw = _decode_citizen_photo(payload)
    audit = append_audit(
        db,
        AuditInput(
            "HUMAN",
            actor.id,
            "citizen.before_photo_uploaded",
            "grievance",
            g.id,
            "succeeded",
            f"location_{payload.location_status}",
        ),
    )
    row = _build_evidence_row(
        grievance_id=g.id,
        draft_id=g.source_draft_id,
        actor_id=actor.id,
        payload=payload,
        media_type=media_type,
        raw=raw,
        audit_id=audit.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _citizen_evidence_view(row)
