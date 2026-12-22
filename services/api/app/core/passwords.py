"""Password hashing via pwdlib's recommended Argon2id configuration."""

from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

password_hasher = PasswordHash.recommended()
_DUMMY_HASH = password_hasher.hash("fictional dummy verification value")


def hash_password(password: str) -> str:
    if not 12 <= len(password) <= 128:
        raise ValueError("Password must contain 12 to 128 characters")
    return password_hasher.hash(password)


def verify_password(password: str, stored_hash: str | None) -> tuple[bool, str | None]:
    try:
        valid, upgraded = password_hasher.verify_and_update(password, stored_hash or _DUMMY_HASH)
        return bool(valid and stored_hash), upgraded if stored_hash and valid else None
    except (UnknownHashError, ValueError, TypeError):
        password_hasher.verify(password, _DUMMY_HASH)
        return False, None
