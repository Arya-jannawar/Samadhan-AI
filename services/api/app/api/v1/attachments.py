"""Lab-only evidence uploads. Content is stored privately and never sent to a model."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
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
