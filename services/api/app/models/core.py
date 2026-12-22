import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def uuid_pk() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[str] = uuid_pk()
    external_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    categories: Mapped[list["Category"]] = relationship(back_populates="department")
    historical_grievances: Mapped[list["HistoricalGrievance"]] = relationship(back_populates="department")


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[str] = uuid_pk()
    external_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    responsible_department_id: Mapped[str] = mapped_column(ForeignKey("departments.id"), nullable=False)
    is_sensitive: Mapped[bool | None] = mapped_column(Boolean)
    is_identity_hiding: Mapped[bool | None] = mapped_column(Boolean)
    source_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    department: Mapped[Department] = relationship(back_populates="categories")
    historical_grievances: Mapped[list["HistoricalGrievance"]] = relationship(back_populates="category")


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
    id: Mapped[str] = uuid_pk()
    reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False, default="registered")


class ImportRun(Base):
    __tablename__ = "dataset_import_runs"
    __table_args__ = (UniqueConstraint("dataset_name", "checksum", name="uq_import_checksum"),)
    id: Mapped[str] = uuid_pk()
    dataset_name: Mapped[str] = mapped_column(String(128), nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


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
    confidence: Mapped[float | None] = mapped_column(nullable=True)
