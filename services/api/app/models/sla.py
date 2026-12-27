"""Per-grievance policy and decision history. No group-owned deadlines."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.core import uuid_pk
from app.models.grievance import UTCDateTime


class SlaClock(Base):
    __tablename__ = "sla_clocks"
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), primary_key=True)
    policy: Mapped[dict] = mapped_column(sa.JSON)
    registration: Mapped[datetime] = mapped_column(UTCDateTime())
    original_deadline: Mapped[datetime] = mapped_column(UTCDateTime())
    __table_args__ = (sa.CheckConstraint("original_deadline > registration"),)


class SlaMandate(Base):
    __tablename__ = "sla_mandates"
    actor_id: Mapped[str] = mapped_column(sa.ForeignKey("users.id"), primary_key=True)
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"), primary_key=True)
    operation: Mapped[str] = mapped_column(sa.String(12), primary_key=True)
    __table_args__ = (sa.CheckConstraint("operation IN ('review','adjust')"),)


class SlaAdjustment(Base):
    __tablename__ = "sla_adjustments"
    grievance_id: Mapped[str] = mapped_column(
        sa.ForeignKey("sla_clocks.grievance_id"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    deadline: Mapped[datetime] = mapped_column(UTCDateTime())
    policy_basis: Mapped[str] = mapped_column(sa.String(64))
    audit_id: Mapped[str] = mapped_column(sa.ForeignKey("audit_events.id"), unique=True)
    __table_args__ = (sa.CheckConstraint("version > 0"),)


class SlaAssessment(Base):
    __tablename__ = "sla_assessments"
    id: Mapped[str] = uuid_pk()
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), index=True)
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"))
    snapshot: Mapped[dict] = mapped_column(sa.JSON)
    audit_id: Mapped[str] = mapped_column(sa.ForeignKey("audit_events.id"), unique=True)


class SlaAlert(Base):
    __tablename__ = "sla_alerts"
    id: Mapped[str] = uuid_pk()
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), index=True)
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"))
    kind: Mapped[str] = mapped_column(sa.String(32))
    active_slot: Mapped[int | None]
    assessment_id: Mapped[str] = mapped_column(sa.ForeignKey("sla_assessments.id"))
    __table_args__ = (
        sa.UniqueConstraint("grievance_id", "kind", "active_slot"),
        sa.CheckConstraint("active_slot IS NULL OR active_slot=1"),
        sa.CheckConstraint(
            "kind IN ('approaching_deadline','elevated_risk','actual_breach','policy_unavailable','escalation_review')"
        ),
    )


class SlaProposal(Base):
    __tablename__ = "sla_proposals"
    id: Mapped[str] = uuid_pk()
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), index=True)
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"))
    basis: Mapped[str] = mapped_column(sa.String(64))
    assessment_id: Mapped[str] = mapped_column(sa.ForeignKey("sla_assessments.id"))
    reason: Mapped[str] = mapped_column(sa.String(24))
    state: Mapped[str] = mapped_column(sa.String(12))
    version: Mapped[int]
    decision_audit_id: Mapped[str | None] = mapped_column(
        sa.ForeignKey("audit_events.id"), unique=True
    )
    __table_args__ = (
        sa.UniqueConstraint("grievance_id", "basis"),
        sa.CheckConstraint("reason IN ('actual_breach','elevated_risk')"),
        sa.CheckConstraint(
            "(state='pending' AND version=1 AND decision_audit_id IS NULL) OR (state IN ('accepted','rejected') AND version=2 AND decision_audit_id IS NOT NULL)"
        ),
    )
