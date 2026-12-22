"""Identity data structures only; no authentication or authorization service."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.core import Department, uuid_pk


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "email = lower(trim(email)) AND length(email) > 0", name="ck_users_normalized_email"
        ),
    )
    id: Mapped[str] = uuid_pk()
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    roles: Mapped[list["UserRole"]] = relationship(back_populates="user")


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint(
            "(code IN ('citizen', 'system_admin') AND scope_type = 'global') OR (code IN ('officer', 'department_admin') AND scope_type = 'department')",
            name="ck_roles_scope",
        ),
        UniqueConstraint("id", "scope_type", name="uq_roles_id_scope"),
    )
    id: Mapped[str] = uuid_pk()
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[str] = uuid_pk()
    code: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        ForeignKeyConstraint(
            ["role_id", "scope_type"],
            ["roles.id", "roles.scope_type"],
            name="fk_user_roles_role_scope",
        ),
        CheckConstraint(
            "(scope_type = 'global' AND department_id IS NULL) OR (scope_type = 'department' AND department_id IS NOT NULL)",
            name="ck_user_roles_department_scope",
        ),
        UniqueConstraint("user_id", "role_id", "department_id", name="uq_user_role_department"),
        Index(
            "uq_user_role_global",
            "user_id",
            "role_id",
            unique=True,
            sqlite_where=text("department_id IS NULL"),
            postgresql_where=text("department_id IS NULL"),
        ),
    )
    id: Mapped[str] = uuid_pk()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    role_id: Mapped[str] = mapped_column(String(36), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    user: Mapped[User] = relationship(back_populates="roles")
    role: Mapped[Role] = relationship()
    department: Mapped[Department | None] = relationship()


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id"), primary_key=True)
    permission_id: Mapped[str] = mapped_column(ForeignKey("permissions.id"), primary_key=True)
