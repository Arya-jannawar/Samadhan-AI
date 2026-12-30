"""Department work and its append-only hand-off history."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.core import uuid_pk
from app.models.grievance import UTCDateTime


class DepartmentTask(Base):
    __tablename__ = "department_tasks"
    __table_args__ = (
        sa.CheckConstraint("status IN ('pending','active','completed','intervention')"),
        sa.CheckConstraint("version > 0"),
    )

    id: Mapped[str] = uuid_pk()
    grievance_id: Mapped[str] = mapped_column(sa.ForeignKey("grievances.id"), index=True)
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"), index=True)
    owner_id: Mapped[str] = mapped_column(sa.ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(sa.String(32))
    deadline: Mapped[datetime] = mapped_column(UTCDateTime())
    status: Mapped[str] = mapped_column(sa.String(16))
    dependencies: Mapped[list[str]] = mapped_column(sa.JSON)
    version: Mapped[int]


class DepartmentTaskEvent(Base):
    __tablename__ = "department_task_events"
    __table_args__ = (sa.UniqueConstraint("task_id", "version"),)

    audit_id: Mapped[str] = mapped_column(sa.ForeignKey("audit_events.id"), primary_key=True)
    task_id: Mapped[str] = mapped_column(sa.ForeignKey("department_tasks.id"))
    version: Mapped[int]
    action: Mapped[str] = mapped_column(sa.String(20))
    department_id: Mapped[str] = mapped_column(sa.ForeignKey("departments.id"))
    requested_department_id: Mapped[str | None] = mapped_column(sa.ForeignKey("departments.id"))
    owner_id: Mapped[str] = mapped_column(sa.ForeignKey("users.id"))
