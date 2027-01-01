"""Private officer evidence. Client observations never authorize a case transition."""

import base64
import binascii
from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.v1.attachments import FORMATS, LIMIT
from app.api.v1.casework import Actor, Limit, Offset, Sessions, private
from app.core.errors import DomainError
from app.models import AuditEvent, Grievance, User
from app.models.field_review import FieldReview, GrievanceEvidence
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


class OfficerNotesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changed: str | None = Field(default=None, max_length=500)
    matches: str | None = Field(default=None, max_length=500)
    suspicious: str | None = Field(default=None, max_length=500)
    uncertain: str | None = Field(default=None, max_length=500)


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    case_version: int = Field(strict=True, ge=1)
    before: PhotoInput | None = None
    after: PhotoInput | None = None
    before_evidence_id: UUID | None = None
    after_evidence_id: UUID | None = None
    reported_match: Literal["exact", "near", "crop", "uncertain"]
    changed_regions: int = Field(strict=True, ge=0, le=64)
    officer_notes: OfficerNotesInput | None = None

    @model_validator(mode="after")
    def _validate_sources(self):
        if (self.before is None) == (self.before_evidence_id is None):
            raise ValueError("Provide either before photo or before_evidence_id")
        if (self.after is None) == (self.after_evidence_id is None):
            raise ValueError("Provide either after photo or after_evidence_id")
        return self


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


def _resolve_side(db, grievance, raw_photo: PhotoInput | None, evidence_id: UUID | None, expected_side: str):
    if raw_photo is not None:
        raw = raw_photo.content()
        digest = sha256(raw).hexdigest()
        meta = raw_photo.model_dump(mode="json", exclude={"data"}) | {"sha256": digest}
        return raw, digest, meta
    ev = db.get(GrievanceEvidence, str(evidence_id))
    belongs = ev is not None and (
        ev.grievance_id == grievance.id
        or (grievance.source_draft_id is not None and ev.draft_id == grievance.source_draft_id)
    )
    if not belongs or ev.side != expected_side or not ev.content:
        raise casework.hidden()
    if ev.media_type not in ("image/png", "image/jpeg"):
        raise DomainError("photo_format", "Unsupported photo format", 415)
    meta = {
        "locality": ev.coarse_locality,
        "captured_at": ev.captured_at.isoformat() if ev.captured_at else None,
        "media": ev.media_type,
        "sha256": ev.sha256,
        "evidence_id": ev.id,
    }
    return ev.content, ev.sha256, meta


def _record(sessions, actor, dep, gid, body, correlation):
    with casework.transaction(sessions, write=True) as db:
        grievance = _scope(db, actor, dep, gid, write=True)
        before, first_hash, before_meta = _resolve_side(
            db, grievance, body.before, body.before_evidence_id, "before",
        )
        after, second_hash, after_meta = _resolve_side(
            db, grievance, body.after, body.after_evidence_id, "after",
        )
        if body.reported_match == "exact" and first_hash != second_hash:
            raise DomainError("comparison_mismatch", "Exact comparison conflicts with supplied evidence", 422)
        observations: dict = {
            "exact_reuse": first_hash == second_hash,
            "reported_match": body.reported_match,
            "changed_regions": body.changed_regions,
            "before": before_meta,
            "after": after_meta,
        }
        if body.officer_notes is not None:
            cleaned = {
                k: v.strip()
                for k, v in body.officer_notes.model_dump().items()
                if isinstance(v, str) and v.strip()
            }
            if cleaned:
                observations["officer_notes"] = cleaned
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


class OfficerAfterPhotoInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    media: Literal["image/png", "image/jpeg"]
    data: str = Field(min_length=1, max_length=ENCODED_LIMIT)
    captured_at: AwareDatetime | None = None
    capture_source: Literal["camera", "upload"] = "upload"
    location_status: Literal["consented", "declined", "unavailable"] = "unavailable"
    coarse_locality: str | None = Field(default=None, min_length=1, max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=100000)

    def content(self) -> bytes:
        try:
            raw = base64.b64decode(self.data, validate=True)
        except (ValueError, binascii.Error):
            raise DomainError("photo_encoding", "Invalid photo encoding", 422) from None
        if not raw:
            raise DomainError("photo_format", "Choose a PNG or JPEG file", 415)
        if len(raw) > LIMIT:
            raise DomainError("photo_size", "Photo exceeds 2 MiB", 413)
        if not raw.startswith(FORMATS[self.media][0]):
            raise DomainError("photo_format", "Photo header does not match its format", 415)
        return raw


def _evidence_staff_view(db, row: GrievanceEvidence | None) -> dict | None:
    if row is None:
        return None
    uploader = db.get(User, row.uploaded_by_id)
    return {
        "id": row.id,
        "side": row.side,
        "uploaded_by_name": uploader.display_name if uploader else None,
        "media_type": row.media_type,
        "sha256": row.sha256,
        "captured_at": row.captured_at,
        "capture_source": row.capture_source,
        "location_status": row.location_status,
        "coarse_locality": row.coarse_locality,
        "coarse_latitude": row.coarse_latitude,
        "coarse_longitude": row.coarse_longitude,
        "precise_latitude": row.precise_latitude,
        "precise_longitude": row.precise_longitude,
        "accuracy_m": row.accuracy_m,
        "created_at": row.created_at,
    }


@router.get("/departments/{dep}/cases/{gid}/evidence")
def case_evidence(dep: UUID, gid: UUID, actor: Actor, sessions: Sessions):
    with casework.transaction(sessions) as db:
        g = _scope(db, actor.id, str(dep), str(gid))
        before = db.scalar(
            select(GrievanceEvidence)
            .where(
                GrievanceEvidence.side == "before",
                (GrievanceEvidence.grievance_id == g.id)
                | ((GrievanceEvidence.draft_id == g.source_draft_id) if g.source_draft_id else False),
            )
            .order_by(GrievanceEvidence.created_at.desc())
            .limit(1)
        )
        after = db.scalar(
            select(GrievanceEvidence)
            .where(GrievanceEvidence.grievance_id == g.id, GrievanceEvidence.side == "after")
            .order_by(GrievanceEvidence.created_at.desc())
            .limit(1)
        )
        before_requested = (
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
        reviews = [
            _view(row, db)
            for row in db.scalars(
                select(FieldReview)
                .where(FieldReview.grievance_id == str(gid))
                .order_by(FieldReview.created_at.desc(), FieldReview.id)
                .limit(25)
            )
        ]
        return {
            "before": _evidence_staff_view(db, before),
            "after": _evidence_staff_view(db, after),
            "before_requested": before_requested,
            "reviews": reviews,
        }


@router.post("/departments/{dep}/cases/{gid}/after-photo", status_code=201)
def capture_after_photo(
    dep: UUID, gid: UUID, body: OfficerAfterPhotoInput, actor: Actor, sessions: Sessions, request: Request
):
    raw = body.content()
    digest = sha256(raw).hexdigest()
    has_coords = (
        body.location_status == "consented"
        and body.latitude is not None
        and body.longitude is not None
    )
    with casework.transaction(sessions, write=True) as db:
        g = _scope(db, actor.id, str(dep), str(gid), write=True)
        audit = append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor.id,
                "officer.after_photo_captured",
                "grievance",
                g.id,
                "succeeded",
                f"location_{body.location_status if has_coords or body.location_status in ('declined', 'unavailable') else 'unavailable'}",
                request.state.correlation_id,
            ),
        )
        row = GrievanceEvidence(
            grievance_id=g.id,
            draft_id=None,
            side="after",
            uploaded_by_id=actor.id,
            media_type=body.media,
            content=raw,
            sha256=digest,
            captured_at=body.captured_at,
            capture_source=body.capture_source,
            location_status=body.location_status if has_coords or body.location_status in ("declined", "unavailable") else "unavailable",
            coarse_locality=body.coarse_locality or g.locality,
            coarse_latitude=round(body.latitude, 2) if has_coords else None,
            coarse_longitude=round(body.longitude, 2) if has_coords else None,
            precise_latitude=body.latitude if has_coords else None,
            precise_longitude=body.longitude if has_coords else None,
            accuracy_m=body.accuracy_m if has_coords else None,
            audit_id=audit.id,
            created_at=datetime.now(UTC),
        )
        db.add(row)
        db.flush()
        return _evidence_staff_view(db, row)


@router.post("/departments/{dep}/cases/{gid}/request-before-photo")
def request_before_photo(dep: UUID, gid: UUID, actor: Actor, sessions: Sessions, request: Request):
    with casework.transaction(sessions, write=True) as db:
        g = _scope(db, actor.id, str(dep), str(gid), write=True)
        append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor.id,
                "case.before_photo_requested",
                "grievance",
                g.id,
                "succeeded",
                "before_photo_requested",
                request.state.correlation_id,
            ),
        )
        return {"requested": True}


@router.get("/departments/{dep}/cases/{gid}/evidence/{eid}/download")
def download_evidence_photo(dep: UUID, gid: UUID, eid: UUID, actor: Actor, sessions: Sessions):
    with casework.transaction(sessions, write=True) as db:
        g = _scope(db, actor.id, str(dep), str(gid))
        row = db.get(GrievanceEvidence, str(eid))
        if row is None or (
            row.grievance_id != g.id and (not g.source_draft_id or row.draft_id != g.source_draft_id)
        ):
            raise casework.hidden()
        append_audit(
            db,
            AuditInput(
                "HUMAN",
                actor.id,
                "attachment.download",
                "grievance",
                g.id,
                "allowed",
                "private_file_released",
            ),
        )
        ext = "png" if row.media_type == "image/png" else "jpg"
        return Response(
            row.content,
            media_type="application/octet-stream",
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": f'attachment; filename="{row.side}-{row.id[:8]}.{ext}"',
            },
        )
