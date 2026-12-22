"""Short-lived proof that a particular draft version was returned in a preview."""

import base64
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings
from app.core.errors import DomainError


def issue_preview(actor_id: str, draft_id: str, version: int, config: Settings) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": actor_id,
            "draft": draft_id,
            "version": version,
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "iss": config.jwt_issuer,
            "aud": config.jwt_audience + ":preview",
            "token_type": "draft_preview",
        },
        base64.urlsafe_b64decode(config.jwt_secret.get_secret_value()),
        algorithm="HS256",
    )


def validate_preview(
    token: str, actor_id: str, draft_id: str, version: int, config: Settings
) -> bool:
    """Validate signature and claims, returning whether it is expired.

    Expiry is checked by the registration service: expired tokens may only
    identify an already completed owner-authorized replay, never a new write.
    """
    try:
        claims = jwt.decode(
            token,
            base64.urlsafe_b64decode(config.jwt_secret.get_secret_value()),
            algorithms=["HS256"],
            issuer=config.jwt_issuer,
            audience=config.jwt_audience + ":preview",
            options={
                "require": ["sub", "draft", "version", "iat", "exp", "iss", "aud", "token_type"],
                "verify_exp": False,
            },
        )
        if (
            claims["sub"] != actor_id
            or claims["draft"] != draft_id
            or type(claims["version"]) is not int
            or claims["version"] != version
            or claims["token_type"] != "draft_preview"
            or claims["aud"] != config.jwt_audience + ":preview"
            or type(claims["iat"]) is not int
            or type(claims["exp"]) is not int
            or claims["iat"] < 0
            or claims["exp"] <= claims["iat"]
            or claims["exp"] - claims["iat"] > 900
        ):
            raise jwt.InvalidTokenError("Invalid preview")
        return claims["exp"] <= int(datetime.now(UTC).timestamp())
    except (jwt.InvalidTokenError, TypeError, ValueError, OverflowError):
        raise DomainError("preview_invalid", "Preview is invalid or expired", 409) from None
