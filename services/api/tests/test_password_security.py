import pytest
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.passwords import hash_password, verify_password


def test_argon_salts_verification_and_invalid_hash():
    password = "Fictional passphrase \u2603 123"
    first = hash_password(password)
    second = hash_password(password)
    assert first.startswith("$argon2id$") and first != password and first != second
    assert verify_password(password, first)[0]
    assert not verify_password("wrong fictional password", first)[0]
    assert not verify_password(password, "invalid hash")[0]
    assert not verify_password(password, None)[0]


def test_successful_verification_returns_upgraded_hash():
    password = "fictional passphrase for upgrade"
    old = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=8192),)).hash(password)
    valid, upgraded = verify_password(password, old)
    assert valid and upgraded and upgraded != old
    assert verify_password(password, upgraded)[0]


@pytest.mark.parametrize("length", [0, 11, 129])
def test_password_lengths(length):
    with pytest.raises(ValueError):
        hash_password("x" * length)
