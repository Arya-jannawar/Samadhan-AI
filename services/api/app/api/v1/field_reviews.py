"""Private officer evidence. Client observations never authorize a case transition."""

import base64
import binascii
from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.v1.attachments import FORMATS, LIMIT
from app.api.v1.casework import Actor, Limit, Offset, Sessions, private
from app.core.errors import DomainError
from app.models import Grievance
from app.models.field_review import FieldReview
from app.services import casework
from app.services.audit import AuditInput, append_audit
from app.services.authorization import authorize
from app.services.department_tasks import check_scope

router = APIRouter(prefix="/casework", dependencies=[Depends(private)])
ENCODED_LIMIT = 4 * ((LIMIT + 2) // 3)
REQUEST_LIMIT = 2 * ENCODED_LIMIT + 8192


class PhotoInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    media: Literal["image/png", "image/jpeg"]
    data: str = Field(min_length=1, max_length=ENCODED_LIMIT)
    locality: str | None = Field(default=None, min_length=1, max_length=255)
    captured_at: AwareDatetime | None = None

    def content(self) -> bytes:
        try:
            raw = base64.b64decode(self.data, validate=True)
        except (ValueError, binascii.Error):
            raise DomainError("photo_encoding", "Invalid photo encoding", 422) from None
        if len(raw) > LIMIT:
            raise DomainError("photo_size", "Photo exceeds 2 MiB", 413)
        if not raw.startswith(FORMATS[self.media][0]):
            raise DomainError("photo_format", "Photo header does not match its format", 415)
        return raw


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    case_version: int = Field(strict=True, ge=1)
    before: PhotoInput
    after: PhotoInput
    reported_match: Literal["exact", "near", "crop", "uncertain"]
    changed_regions: int = Field(strict=True, ge=0, le=64)


def _scope(db, actor, dep, gid, *, write=False):
    if write and not authorize(db, actor, "grievance.update_department", department_id=dep).allowed:
        raise casework.hidden()
    row = db.scalar(casework.visible(db, actor, dep).where(
        Grievance.id == gid, Grievance.department_id == dep,
    ))
    if row is None:
        raise casework.hidden()
    # The live lab also has protected photo policies. Require the case-specific
    # mandates checked by visible(), and never expose the complaint in this view.
    if not db.info.get("live_policy"):
        check_scope(db, gid)
    return row


def _view(row,db=None):
    verdict=None
    if db and db.info.get("live_policy"):
        from app.services.live_cases import Verdict
        decision=db.get(Verdict,row.id)
        verdict=decision.approved if decision else None
    return {
        "approved":verdict, "id": row.id, "case_version": row.case_version, "created_at": row.created_at,
        "requires_human_review": True, **row.observations,
    }


def _record(sessions, actor, dep, gid, body, correlation):
    before, after = body.before.content(), body.after.content()
    first_hash, second_hash = sha256(before).hexdigest(), sha256(after).hexdigest()
    if body.reported_match == "exact" and first_hash != second_hash:
        raise DomainError("comparison_mismatch", "Exact comparison conflicts with supplied evidence", 422)
    observations = {
        "exact_reuse": first_hash == second_hash,
        "reported_match": body.reported_match,
        "changed_regions": body.changed_regions,
        "before": body.before.model_dump(mode="json", exclude={"data"}) | {"sha256": first_hash},
        "after": body.after.model_dump(mode="json", exclude={"data"}) | {"sha256": second_hash},
    }
    with casework.transaction(sessions, write=True) as db:
        grievance = _scope(db, actor, dep, gid, write=True)
        prior = db.scalar(select(FieldReview).where(
            FieldReview.grievance_id == gid, FieldReview.request_id == str(body.request_id),
        ))
        if prior:
            if prior.case_version != body.case_version or prior.observations != observations:
                raise casework.conflict()
            return _view(prior)
        if grievance.version != body.case_version:
            raise casework.conflict()
        audit = append_audit(db, AuditInput(
            "HUMAN", actor, "case.field_review", "grievance", gid,
            "succeeded", "field_observations_recorded", correlation,
        ))
        row = FieldReview(
            grievance_id=gid, case_version=body.case_version, request_id=str(body.request_id),
            audit_id=audit.id, created_at=datetime.now(UTC), observations=observations,
            before_photo=before, after_photo=after,
        )
        db.add(row)
        db.flush()
        return _view(row)


@router.get("/departments/{dep}/cases/{gid}/field-reviews")
def field_reviews(dep: UUID, gid: UUID, actor: Actor, sessions: Sessions,
                  limit: Limit = 25, offset: Offset = 0):
    with casework.transaction(sessions) as db:
        _scope(db, actor.id, str(dep), str(gid))
        return [_view(row,db) for row in db.scalars(
            select(FieldReview).where(FieldReview.grievance_id == str(gid))
            .order_by(FieldReview.created_at.desc(), FieldReview.id).limit(limit).offset(offset)
        )]


@router.post("/departments/{dep}/cases/{gid}/field-reviews", status_code=201)
async def add_field_review(dep: UUID, gid: UUID, actor: Actor, sessions: Sessions, request: Request):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > REQUEST_LIMIT:
            raise DomainError("photo_size", "Upload exceeds the photo size limit", 413)
        data.extend(chunk)
    try:
        body = ReviewInput.model_validate_json(data)
    except ValidationError:
        raise DomainError("review_input", "Invalid field review", 422) from None
    return await run_in_threadpool(
        _record, sessions, actor.id, str(dep), str(gid), body, request.state.correlation_id,
    )


@router.get("/departments/{dep}/cases/{gid}/field-reviews/{rid}/{side}")
def download_review_photo(dep: UUID, gid: UUID, rid: UUID, side: Literal["before", "after"],
                          actor: Actor, sessions: Sessions):
    with casework.transaction(sessions, write=True) as db:
        _scope(db, actor.id, str(dep), str(gid))
        row = db.get(FieldReview, str(rid))
        if row is None or row.grievance_id != str(gid):
            raise casework.hidden()
        data = row.before_photo if side == "before" else row.after_photo
        append_audit(db, AuditInput(
            "HUMAN", actor.id, "attachment.download", "grievance", str(gid),
            "allowed", "private_file_released",
        ))
        ext = "png" if row.observations[side]["media"] == "image/png" else "jpg"
        return Response(data, media_type="application/octet-stream", headers={
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="field-{side}.{ext}"',
        })
