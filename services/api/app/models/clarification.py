"""Minimal typed answers to optional clarification prompts."""

from datetime import UTC, datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.core import uuid_pk
from app.models.grievance import UTCDateTime


class ClarificationAnswer(Base):
    __tablename__ = "clarification_answers"
    __table_args__ = (
        Index(
            "uq_clarification_active_draft_question",
            "draft_id",
            "question_type",
            unique=True,
            sqlite_where=text("superseded_at IS NULL"),
            postgresql_where=text("superseded_at IS NULL"),
        ),
        CheckConstraint(
            "question_type IN ('locality', 'taluka', 'onset')", name="ck_clarification_type"
        ),
        CheckConstraint("language IN ('en', 'hi', 'mr')", name="ck_clarification_language"),
        CheckConstraint(
            "(is_unknown = true AND answer IS NULL) OR (is_unknown = false AND answer IS NOT NULL AND length(trim(answer)) > 0)",
            name="ck_clarification_answer",
        ),
    )
    id: Mapped[str] = uuid_pk()
    draft_id: Mapped[str] = mapped_column(
        ForeignKey("grievance_drafts.id"), nullable=False, index=True
    )
    question_type: Mapped[str] = mapped_column(String(32), nullable=False)
    language: Mapped[str] = mapped_column(String(2), nullable=False)
    answer: Mapped[str | None] = mapped_column(String(255))
    is_unknown: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=lambda: datetime.now(UTC)
    )
    superseded_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    draft = relationship("GrievanceDraft")
