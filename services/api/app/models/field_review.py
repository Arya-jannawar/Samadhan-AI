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
