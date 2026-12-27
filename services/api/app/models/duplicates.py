"""Retained canonical pairs, decisions and separately reviewed group rosters."""

from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DuplicateMandate(Base):
    __tablename__ = "duplicate_review_mandates"
    actor_id: Mapped[str] = mapped_column(sa.ForeignKey("users.id"), primary_key=True)
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"), primary_key=True)


class DuplicatePair(Base):
    __tablename__ = "duplicate_pairs"
    __table_args__ = (
        sa.UniqueConstraint("first_id", "second_id"),
        sa.CheckConstraint("first_id < second_id"),
        sa.CheckConstraint("version >= 1 AND first_version >= 1 AND second_version >= 1"),
        sa.CheckConstraint("state IN ('pending','accepted','rejected','withdrawn')"),
    )
    id: Mapped[str] = mapped_column(sa.String(36), primary_key=True, default=lambda: str(uuid4()))
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"))
    first_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), index=True)
    second_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), index=True)
    first_version: Mapped[int]
    second_version: Mapped[int]
    version: Mapped[int] = mapped_column(default=1)
    state: Mapped[str] = mapped_column(sa.String(16), default="pending")
    assessment: Mapped[dict] = mapped_column(sa.JSON)


class DuplicateDecision(Base):
    __tablename__ = "duplicate_decisions"
    __table_args__ = (
        sa.UniqueConstraint("pair_id", "pair_version"),
        sa.CheckConstraint("pair_version >= 2"),
        sa.CheckConstraint("decision IN ('accepted','rejected','withdrawn')"),
    )
    audit_id: Mapped[str] = mapped_column(sa.ForeignKey("audit_events.id"), primary_key=True)
    pair_id: Mapped[str] = mapped_column(sa.ForeignKey("duplicate_pairs.id"))
    pair_version: Mapped[int]
    first_version: Mapped[int]
    second_version: Mapped[int]
    decision: Mapped[str] = mapped_column(sa.String(16))


class DuplicateGroup(Base):
    """Only created for an explicit, completely reviewed roster of three or more members."""

    __tablename__ = "duplicate_groups"
    id: Mapped[str] = mapped_column(sa.String(36), primary_key=True, default=lambda: str(uuid4()))
    roster_key: Mapped[str] = mapped_column(sa.String(64), unique=True)
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"))
    audit_id: Mapped[str] = mapped_column(sa.ForeignKey("audit_events.id"), unique=True)


class DuplicateMember(Base):
    __tablename__ = "duplicate_group_members"
    __table_args__ = (sa.CheckConstraint("grievance_version >= 1"),)
    group_id: Mapped[str] = mapped_column(sa.ForeignKey("duplicate_groups.id"), primary_key=True)
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), primary_key=True)
    grievance_version: Mapped[int]


class DuplicateGroupWithdrawal(Base):
    __tablename__ = "duplicate_group_withdrawals"
    group_id: Mapped[str] = mapped_column(sa.ForeignKey("duplicate_groups.id"), primary_key=True)
    audit_id: Mapped[str] = mapped_column(sa.ForeignKey("audit_events.id"), unique=True)
