"""Reusable guards; resource dependencies must load authoritative server-side records."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user
from app.db.session import get_db
from app.models import User
from app.services.authorization import PERMISSION_SCOPES, authorize


def _enforce(decision) -> None:
    if not decision.allowed:
        raise HTTPException(status_code=403, detail="Permission denied")


def require_global_permission(permission: str) -> Callable:
    if PERMISSION_SCOPES.get(permission) != "global":
        raise ValueError("Permission is not global")

    def guard(
        user: Annotated[User, Depends(current_user)], session: Annotated[Session, Depends(get_db)]
    ) -> User:
        _enforce(authorize(session, user.id, permission))
        return user

    return guard


def require_department_permission(permission: str, resource_loader: Callable) -> Callable:
    if PERMISSION_SCOPES.get(permission) != "department":
        raise ValueError("Permission is not department-scoped")

    def guard(
        user: Annotated[User, Depends(current_user)],
        session: Annotated[Session, Depends(get_db)],
        resource: Annotated[object, Depends(resource_loader)],
    ) -> User:
        _enforce(
            authorize(
                session, user.id, permission, department_id=getattr(resource, "department_id", None)
            )
        )
        return user

    return guard


def require_owned_resource(permission: str, resource_loader: Callable) -> Callable:
    if PERMISSION_SCOPES.get(permission) != "owner":
        raise ValueError("Permission is not ownership-scoped")

    def guard(
        user: Annotated[User, Depends(current_user)],
        session: Annotated[Session, Depends(get_db)],
        resource: Annotated[object, Depends(resource_loader)],
    ) -> User:
        _enforce(
            authorize(session, user.id, permission, owner_id=getattr(resource, "owner_id", None))
        )
        return user

    return guard
