import base64
import traceback
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.tokens import create_access_token, decode_access_token

# Deliberately deterministic and fictional; never use as a deployed secret.
TEST_SECRET = base64.urlsafe_b64encode(bytes(range(32))).decode()


def config():
    return Settings(_env_file=None, auth_enabled=True, jwt_secret=TEST_SECRET)


def test_configuration_fails_closed():
    for secret in (
        None,
        "",
        "replace-with-a-long-random-secret",
        base64.urlsafe_b64encode(b"a" * 32).decode(),
        base64.urlsafe_b64encode(b"replace-with-a-long-random-secret").decode(),
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, auth_enabled=True, jwt_secret=secret)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, auth_enabled=True, jwt_secret=TEST_SECRET, jwt_algorithm="none")


def test_invalid_configuration_redacts_secret_from_all_error_representations():
    secret = "fictional-sensitive-signing-secret"
    database_url = "postgresql://fictional:fictional-secret@localhost/db"
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, auth_enabled=True, jwt_secret=secret, database_url=database_url)
    for rendered in (
        str(error.value),
        repr(error.value),
        error.value.json(),
        str(error.value.errors()),
        "".join(traceback.format_exception(error.value)),
    ):
        assert (
            secret not in rendered
            and database_url not in rendered
            and "fictional-secret" not in rendered
        )


def test_token_claims_and_validation():
    settings = config()
    token = create_access_token("fictional-user-id", settings)
    payload = decode_access_token(token, settings)
    assert {"sub", "iat", "exp", "iss", "aud", "jti", "token_type"} <= payload.keys()
    assert payload["sub"] == "fictional-user-id" and payload["token_type"] == "access"
    assert not {"password", "email", "role", "department_id"}.intersection(payload)
    key = base64.urlsafe_b64decode(TEST_SECRET)
    invalid = [
        jwt.encode(
            {**payload, "exp": datetime.now(UTC) - timedelta(seconds=1)}, key, algorithm="HS256"
        ),
        jwt.encode({**payload, "iss": "wrong"}, key, algorithm="HS256"),
        jwt.encode({**payload, "aud": "wrong"}, key, algorithm="HS256"),
        jwt.encode({**payload, "token_type": "refresh"}, key, algorithm="HS256"),
        jwt.encode(
            {key_: value for key_, value in payload.items() if key_ != "jti"},
            key,
            algorithm="HS256",
        ),
        jwt.encode(payload, key + bytes(16), algorithm="HS384"),
        jwt.encode(payload, key=None, algorithm="none"),
        token.rsplit(".", 1)[0]
        + "."
        + ("A" if token.rsplit(".", 1)[1][0] != "A" else "B")
        + token.rsplit(".", 1)[1][1:],
        "malformed",
    ]
    for candidate in invalid:
        with pytest.raises(jwt.InvalidTokenError):
            decode_access_token(candidate, settings)
