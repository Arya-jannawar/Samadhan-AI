import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.grievance import GrievanceDraft, GrievanceStatusEvent
    from app.models.identity import User


def uuid_pk() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[str] = uuid_pk()
    external_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    categories: Mapped[list["Category"]] = relationship(back_populates="department")
    historical_grievances: Mapped[list["HistoricalGrievance"]] = relationship(
        back_populates="department"
    )


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[str] = uuid_pk()
    external_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    responsible_department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.id"), nullable=False
    )
    is_sensitive: Mapped[bool | None] = mapped_column(Boolean)
    is_identity_hiding: Mapped[bool | None] = mapped_column(Boolean)
    source_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    department: Mapped[Department] = relationship(back_populates="categories")
    historical_grievances: Mapped[list["HistoricalGrievance"]] = relationship(
        back_populates="category"
    )


class CategoryPolicyWrite(Base):
    """Latest coordinated change, used only to verify imports."""

    __tablename__ = "category_policy_writes"
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"), primary_key=True)
    sensitive: Mapped[bool] = mapped_column(Boolean(create_constraint=True), nullable=False)
    identity_hiding: Mapped[bool] = mapped_column(Boolean(create_constraint=True), nullable=False)


class HistoricalGrievance(Base):
    __tablename__ = "historical_grievances"
    __table_args__ = (UniqueConstraint("external_id", name="uq_historical_external_id"),)
    id: Mapped[str] = uuid_pk()
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"), nullable=False)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id"), nullable=False)
    source_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    category: Mapped[Category] = relationship(back_populates="historical_grievances")
    department: Mapped[Department] = relationship(back_populates="historical_grievances")


class Grievance(Base):
    """Live confirmed submissions. Dataset importer never writes this table."""

    __tablename__ = "grievances"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_grievances_version"),
        CheckConstraint(
            "source_draft_id IS NULL OR status IN ('registered', 'awaiting_human_review', 'routed', 'in_progress', 'resolved', 'closed', 'reopened')",
            name="ck_grievances_managed_status",
        ),
        CheckConstraint(
            "human_review_required = true OR (sensitive_snapshot IS NOT NULL AND identity_hiding_snapshot IS NOT NULL AND sensitive_snapshot = false AND identity_hiding_snapshot = false)",
            name="ck_grievances_privacy_review",
        ),
        CheckConstraint(
            "language IS NULL OR language IN ('en', 'hi', 'mr')", name="ck_grievances_language"
        ),
        CheckConstraint(
            "source_draft_id IS NULL OR (owner_id IS NOT NULL AND complaint_text IS NOT NULL AND language IS NOT NULL)",
            name="ck_grievances_managed_required",
        ),
        CheckConstraint(
            "source_draft_id IS NULL OR human_review_required = true OR (category_id IS NOT NULL AND department_id IS NOT NULL)",
            name="ck_grievances_unresolved_review",
        ),
    )
    id: Mapped[str] = uuid_pk()
    reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False, default="registered")
    source_draft_id: Mapped[str | None] = mapped_column(
        ForeignKey("grievance_drafts.id"), unique=True
    )
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    category_id: Mapped[str | None] = mapped_column(ForeignKey("categories.id"), index=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"), index=True)
    complaint_text: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(2))
    locality: Mapped[str | None] = mapped_column(String(255))
    taluka: Mapped[str | None] = mapped_column(String(255))
    sensitive_snapshot: Mapped[bool | None] = mapped_column(Boolean)
    identity_hiding_snapshot: Mapped[bool | None] = mapped_column(Boolean)
    human_review_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), onupdate=func.now()
    )
    source_draft: Mapped["GrievanceDraft | None"] = relationship()
    owner: Mapped["User | None"] = relationship()
    category: Mapped[Category | None] = relationship()
    department: Mapped[Department | None] = relationship()
    status_events: Mapped[list["GrievanceStatusEvent"]] = relationship(
        back_populates="grievance", passive_deletes="all"
    )


class ImportRun(Base):
    __tablename__ = "dataset_import_runs"
    __table_args__ = (UniqueConstraint("dataset_name", "checksum", name="uq_import_checksum"),)
    id: Mapped[str] = uuid_pk()
    dataset_name: Mapped[str] = mapped_column(String(128), nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = uuid_pk()
    actor_id: Mapped[str | None] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    target_type: Mapped[str] = mapped_column(String(128), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    actor_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float(), nullable=True)
