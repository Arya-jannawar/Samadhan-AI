"""Retained officer observations about a pair of privately stored field photos."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.core import uuid_pk
from app.models.grievance import UTCDateTime


class FieldReview(Base):
    __tablename__ = "field_reviews"
    __table_args__ = (sa.UniqueConstraint("grievance_id", "request_id"),)

    id: Mapped[str] = uuid_pk()
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), index=True)
    case_version: Mapped[int]
    request_id: Mapped[str] = mapped_column(sa.String(36))
    audit_id: Mapped[str] = mapped_column(sa.ForeignKey("audit_events.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    before_photo: Mapped[bytes] = mapped_column(sa.LargeBinary, deferred=True)
    after_photo: Mapped[bytes] = mapped_column(sa.LargeBinary, deferred=True)
    observations: Mapped[dict] = mapped_column(sa.JSON)


class GrievanceEvidence(Base):
    __tablename__ = "grievance_evidence"

    id: Mapped[str] = uuid_pk()
    grievance_id: Mapped[str | None] = mapped_column(
        sa.ForeignKey("grievances.id"), nullable=True, index=True
    )
    draft_id: Mapped[str | None] = mapped_column(
        sa.ForeignKey("grievance_drafts.id"), nullable=True, index=True
    )
    side: Mapped[str] = mapped_column(sa.String(16))  # "before" | "after"
    uploaded_by_id: Mapped[str] = mapped_column(sa.ForeignKey("users.id"), index=True)
    media_type: Mapped[str] = mapped_column(sa.String(32))
    content: Mapped[bytes] = mapped_column(sa.LargeBinary, deferred=True)
    sha256: Mapped[str] = mapped_column(sa.String(64))
    captured_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    capture_source: Mapped[str] = mapped_column(sa.String(16), default="upload")
    location_status: Mapped[str] = mapped_column(sa.String(16), default="unavailable")
    coarse_locality: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)
    coarse_latitude: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    coarse_longitude: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    precise_latitude: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    precise_longitude: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    accuracy_m: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    audit_id: Mapped[str | None] = mapped_column(sa.ForeignKey("audit_events.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
