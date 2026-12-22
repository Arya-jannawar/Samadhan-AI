"""Persisted intake primitives. No workflow or external processing is implemented."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from sqlalchemy.types import TypeDecorator

from app.db.base import Base
from app.models.core import Grievance, uuid_pk

DRAFT_STATES = (
    "captured",
    "awaiting_clarification",
    "awaiting_citizen_confirmation",
    "needs_human_review",
    "confirmed",
    "abandoned",
)
GRIEVANCE_STATES = (
    "registered",
    "awaiting_human_review",
    "routed",
    "in_progress",
    "resolved",
    "closed",
    "reopened",
)
STATUS_REASONS = {
    "registered",
    "review_required",
    "review_completed",
    "routed",
    "work_started",
    "resolved",
    "closed",
    "citizen_dispute",
    "reopened",
}


class UTCDateTime(TypeDecorator):
    """Normalize UTC on read because SQLite drops timezone offsets."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None:
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Timezone-aware timestamp required")
            return value.astimezone(UTC)
        return None

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class GrievanceDraft(Base):
    __tablename__ = "grievance_drafts"
    __table_args__ = (
        CheckConstraint("language IN ('en', 'hi', 'mr')", name="ck_drafts_language"),
        CheckConstraint(
            "state IN ('captured', 'awaiting_clarification', 'awaiting_citizen_confirmation', 'needs_human_review', 'confirmed', 'abandoned')",
            name="ck_drafts_state",
        ),
        CheckConstraint(
            "classification_state IN ('unclassified', 'proposed', 'classified')",
            name="ck_drafts_classification",
        ),
        CheckConstraint(
            "classification_state = 'unclassified' OR proposed_category_id IS NOT NULL",
            name="ck_drafts_category",
        ),
        CheckConstraint(
            "classification_state = 'classified' OR human_review_required = true",
            name="ck_drafts_unknown_review",
        ),
        CheckConstraint("version >= 1", name="ck_drafts_version"),
        CheckConstraint(
            "(state = 'confirmed' AND confirmed_at IS NOT NULL AND confirmed_by_id IS NOT NULL AND confirmed_by_id = owner_id) OR (state <> 'confirmed' AND confirmed_at IS NULL AND confirmed_by_id IS NULL)",
            name="ck_drafts_confirmation",
        ),
    )
    id: Mapped[str] = uuid_pk()
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    complaint_text: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(2), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    locality: Mapped[str | None] = mapped_column(String(255))
    taluka: Mapped[str | None] = mapped_column(String(255))
    proposed_category_id: Mapped[str | None] = mapped_column(
        ForeignKey("categories.id"), index=True
    )
    classification_state: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="unclassified"
    )
    human_review_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False, server_default="captured")
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    confirmed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    owner = relationship("User", foreign_keys=[owner_id])
    confirmed_by = relationship("User", foreign_keys=[confirmed_by_id])
    proposed_category = relationship("Category")


class GrievanceStatusEvent(Base):
    __tablename__ = "grievance_status_events"
    __table_args__ = (
        CheckConstraint(
            "previous_status IS NULL OR previous_status IN ('registered', 'awaiting_human_review', 'routed', 'in_progress', 'resolved', 'closed', 'reopened')",
            name="ck_status_events_previous",
        ),
        CheckConstraint(
            "new_status IN ('registered', 'awaiting_human_review', 'routed', 'in_progress', 'resolved', 'closed', 'reopened')",
            name="ck_status_events_new",
        ),
        CheckConstraint("actor_type IN ('HUMAN', 'SYSTEM')", name="ck_status_events_actor_type"),
        CheckConstraint(
            "(actor_type = 'HUMAN' AND actor_id IS NOT NULL) OR (actor_type = 'SYSTEM' AND actor_id IS NULL)",
            name="ck_status_events_actor",
        ),
        CheckConstraint(
            "reason_code IN ('registered', 'review_required', 'review_completed', 'routed', 'work_started', 'resolved', 'closed', 'citizen_dispute', 'reopened')",
            name="ck_status_events_reason",
        ),
        CheckConstraint("length(correlation_id) = 36", name="ck_status_events_correlation"),
    )
    id: Mapped[str] = uuid_pk()
    grievance_id: Mapped[str] = mapped_column(
        ForeignKey("grievances.id"), nullable=False, index=True
    )
    previous_status: Mapped[str | None] = mapped_column(String(32))
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=lambda: datetime.now(UTC)
    )
    correlation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(32), nullable=False)
    grievance: Mapped[Grievance] = relationship(back_populates="status_events")
    actor = relationship("User")

    @validates("correlation_id")
    def validate_correlation(self, key: str, value: str) -> str:
        try:
            if not isinstance(value, str) or str(UUID(value)) != value:
                raise ValueError
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("Invalid correlation identifier") from exc
        return value
