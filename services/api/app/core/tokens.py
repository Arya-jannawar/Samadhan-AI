"""Access tokens; authorization is intentionally outside this module."""

import base64
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings


def create_access_token(user_id: str, settings: Settings) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": user_id,
            "iat": now,
            "exp": now + timedelta(minutes=settings.access_token_minutes),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "jti": str(uuid.uuid4()),
            "token_type": "access",
        },
        base64.urlsafe_b64decode(settings.jwt_secret.get_secret_value()),
        algorithm="HS256",
    )


def decode_access_token(token: str, settings: Settings) -> dict:
    key = base64.urlsafe_b64decode(settings.jwt_secret.get_secret_value())
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "iat", "exp", "iss", "aud", "jti", "token_type"]},
        )
    except (TypeError, ValueError, OverflowError) as exc:
        # PyJWT's numeric-date validators can raise these for malformed JSON types.
        raise jwt.InvalidTokenError("Invalid token claim type") from exc
    if (
        claims["token_type"] != "access"
        or not isinstance(claims["sub"], str)
        or not claims["sub"]
        or not isinstance(claims["jti"], str)
        or not claims["jti"]
        or not isinstance(claims["iss"], str)
        or not isinstance(claims["aud"], str)
        or type(claims["iat"]) is not int
        or type(claims["exp"]) is not int
        or claims["iat"] < 0
        or claims["exp"] <= claims["iat"]
    ):
        raise jwt.InvalidTokenError("Invalid token claims")
    return claims
