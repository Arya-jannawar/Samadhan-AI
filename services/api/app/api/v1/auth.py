from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.core.tokens import create_access_token, decode_access_token
from app.db.session import get_db
from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.auth import authenticate_user, event, register_user

router = APIRouter(prefix="/auth", tags=["authentication"])
bearer = HTTPBearer(auto_error=False)


def auth_settings() -> Settings:
    if not settings.auth_enabled:
        raise HTTPException(status_code=503, detail="Authentication unavailable")
    return settings


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401, detail="Invalid credentials", headers={"WWW-Authenticate": "Bearer"}
    )


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: Annotated[Session, Depends(get_db)],
    config: Annotated[Settings, Depends(auth_settings)],
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        event("invalid_token")
        raise unauthorized()
    try:
        claims = decode_access_token(credentials.credentials, config)
    except jwt.InvalidTokenError:
        event("invalid_token")
        raise unauthorized() from None
    user = session.get(User, claims["sub"])
    if not user or not user.is_active:
        event("disabled_account" if user else "invalid_token")
        raise unauthorized()
    return user


@router.post("/register", response_model=UserResponse, status_code=201)
def register(
    payload: RegisterRequest,
    session: Annotated[Session, Depends(get_db)],
    config: Annotated[Settings, Depends(auth_settings)],
) -> User:
    return register_user(session, payload)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    config: Annotated[Settings, Depends(auth_settings)],
) -> TokenResponse:
    user = authenticate_user(session, payload.email, payload.password)
    if user is None:
        raise unauthorized()
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return TokenResponse(
        access_token=create_access_token(user.id, config),
        expires_in=config.access_token_minutes * 60,
    )


@router.get("/me", response_model=UserResponse)
def me(response: Response, user: Annotated[User, Depends(current_user)]) -> User:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return user
