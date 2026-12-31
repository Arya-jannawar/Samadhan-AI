"""Persistent integration health status and deduplicated administrator alerts."""

from sqlalchemy import JSON, BigInteger, Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class IntegrationHealthRecord(Base):
    __tablename__ = "integration_health_records"

    integration: Mapped[str] = mapped_column(String(48), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    configured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    last_success_at: Mapped[int | None] = mapped_column(BigInteger)
    last_failure_at: Mapped[int | None] = mapped_column(BigInteger)
    error_category: Mapped[str | None] = mapped_column(String(64))
    recovery_status: Mapped[str] = mapped_column(String(32), default="none", nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    updated_at: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class IntegrationAlert(Base):
    __tablename__ = "integration_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    dedup_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    integration: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    resolved_at: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    updated_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
