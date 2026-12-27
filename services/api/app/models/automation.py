"""Isolated action proposals and content-free notification receipts."""

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.core import uuid_pk


class ActionProposal(Base):
    __tablename__ = "action_proposals"
    id: Mapped[str] = uuid_pk()
    actor_id: Mapped[str] = mapped_column(sa.ForeignKey("users.id"))
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"))
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"))
    version: Mapped[int]
    target_id: Mapped[str | None] = mapped_column(sa.String(36))
    kind: Mapped[str] = mapped_column(sa.String(16))
    state: Mapped[str] = mapped_column(sa.String(16))
    request_id: Mapped[str] = mapped_column(sa.String(36))
    correlation_id: Mapped[str] = mapped_column(sa.String(36))
    audit_id: Mapped[str | None] = mapped_column(sa.ForeignKey("audit_events.id"), unique=True)
    __table_args__ = (
        sa.UniqueConstraint("actor_id", "request_id"),
        sa.CheckConstraint("version > 0"),
        sa.CheckConstraint("kind IN ('work_order','start','resolve','route','assign')"),
        sa.CheckConstraint("(kind IN ('route','assign')) = (target_id IS NOT NULL)"),
        sa.CheckConstraint("state IN ('awaiting_approval','rejected','succeeded')"),
        sa.CheckConstraint("(state='awaiting_approval') = (audit_id IS NULL)"),
    )


class NotificationEvent(Base):
    __tablename__ = "notification_outbox"
    id: Mapped[str] = uuid_pk()
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"))
    department_id: Mapped[str | None] = mapped_column(sa.ForeignKey("departments.id"))
    recipient_id: Mapped[str] = mapped_column(sa.ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(sa.String(32))
    correlation_id: Mapped[str] = mapped_column(sa.String(36))
    source_id: Mapped[str] = mapped_column(sa.String(36))
    created_epoch: Mapped[int] = mapped_column(sa.BigInteger)
    __table_args__ = (
        sa.UniqueConstraint("kind", "source_id"),
        sa.CheckConstraint(
            "kind IN ('registered','routed','assigned','resolution_submitted','resolution_accepted','reopened','escalation_approved')"
        ),
    )


class DeliveryAttempt(Base):
    __tablename__ = "mock_delivery_attempts"
    event_id: Mapped[str] = mapped_column(sa.ForeignKey("notification_outbox.id"), primary_key=True)
    attempt: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(sa.String(16))
    __table_args__ = (
        sa.CheckConstraint("attempt BETWEEN 1 AND 3"),
        sa.CheckConstraint("status IN ('simulated','failed')"),
    )
