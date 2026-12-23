import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.email import normalize_email
from app.core.errors import DomainError
from app.core.logging import request_correlation_id
from app.core.passwords import hash_password, verify_password
from app.models import ActorAuthorizationVersion, Role, User, UserRole
from app.schemas.auth import RegisterRequest
from app.services.release_locks import lock_domains

logger = logging.getLogger("app.auth")


def event(code: str) -> None:
    logger.info(
        "authentication_event",
        extra={"event_code": code, "correlation_id": request_correlation_id.get()},
    )


def register_user(session: Session, request: RegisterRequest) -> User:
    password_hash = hash_password(request.password)
    try:
        with session.begin():
            lock_domains(session, shared=True)
            citizen = session.scalar(
                select(Role).where(Role.code == "citizen", Role.scope_type == "global")
            )
            if citizen is None:
                raise DomainError("registration_unavailable", "Registration unavailable", 503)
            user = User(
                email=request.email, password_hash=password_hash, display_name=request.display_name
            )
            session.add(user)
            session.flush()
            session.add(ActorAuthorizationVersion(actor_id=user.id, version=1))
            session.add(UserRole(user_id=user.id, role_id=citizen.id, scope_type="global"))
            session.flush()
    except IntegrityError:
        event("registration_failure")
        raise DomainError("registration_failed", "Unable to register account", 409) from None
    except DomainError:
        event("registration_failure")
        raise
    event("registration_success")
    return user


def authenticate_user(session: Session, email: str, password: str) -> User | None:
    try:
        normalized = normalize_email(email)
    except ValueError:
        normalized = ""
    user = session.scalar(select(User).where(User.email == normalized)) if normalized else None
    valid, upgraded = verify_password(password, user.password_hash if user else None)
    if not user or not valid or not user.is_active:
        if user and not user.is_active:
            event("disabled_account")
        event("login_failure")
        return None
    if upgraded:
        user.password_hash = upgraded
        session.commit()
    event("login_success")
    return user
