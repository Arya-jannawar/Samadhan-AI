"""Case-specific grants and retained human decisions for isolated case management."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.core import uuid_pk
from app.models.grievance import UTCDateTime


class CaseMandate(Base):
    __tablename__ = "case_review_mandates"
    actor_id: Mapped[str] = mapped_column(sa.ForeignKey("users.id"), primary_key=True)
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), primary_key=True)
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"), primary_key=True)
    permission: Mapped[str] = mapped_column(sa.String(48), primary_key=True)
    __table_args__ = (
        sa.CheckConstraint(
            "permission IN ('case.review_initial','case.handle_sensitive','case.handle_identity_hidden')"
        ),
    )


class CaseDecision(Base):
    __tablename__ = "case_decisions"
    id: Mapped[str] = uuid_pk()
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), index=True)
    version: Mapped[int]
    action: Mapped[str] = mapped_column(sa.String(16))
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"))
    category_id: Mapped[str] = mapped_column(sa.ForeignKey("categories.id"))
    assignee_id: Mapped[str | None] = mapped_column(sa.ForeignKey("users.id"))
    resolution_id: Mapped[str | None] = mapped_column(sa.ForeignKey("case_decisions.id"))
    note: Mapped[str | None] = mapped_column(sa.Text)
    audit_id: Mapped[str] = mapped_column(sa.ForeignKey("audit_events.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), server_default=sa.func.now())
    __table_args__ = (
        sa.UniqueConstraint("grievance_id", "version"),
        sa.CheckConstraint("version > 1"),
        sa.CheckConstraint(
            "action IN ('route','transfer','assign','start','resolve','accept','dispute')"
        ),
        sa.CheckConstraint("(action='assign') = (assignee_id IS NOT NULL)"),
        sa.CheckConstraint("(action IN ('accept','dispute')) = (resolution_id IS NOT NULL)"),
    )


class IntakeReferral(Base):
    """One explicit owner referral. It is advisory and cannot change grievance privacy."""
    __tablename__ = "intake_referrals"
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), primary_key=True)
    category_id: Mapped[str] = mapped_column(sa.ForeignKey("categories.id"))
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"))
    audit_id: Mapped[str] = mapped_column(sa.ForeignKey("audit_events.id"), unique=True)
