"""Password validation and Argon2id hashing."""

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError


MIN_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 256

_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=1,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


class PasswordValidationError(ValueError):
    """Password does not satisfy account requirements."""


def validate_password(password):
    if not isinstance(password, str):
        raise PasswordValidationError(
            "Password must be a string."
        )

    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise PasswordValidationError(
            "Password must contain between 15 and 256 characters."
        )

    try:
        password.encode("utf-8")
    except UnicodeError as exc:
        raise PasswordValidationError(
            "Password contains invalid characters."
        ) from exc


def hash_password(password):
    validate_password(password)
    return _hasher.hash(password)


def verify_password(password, password_hash):
    if not isinstance(password, str):
        return False

    if len(password) > MAX_PASSWORD_LENGTH:
        return False

    try:
        password.encode("utf-8")
    except UnicodeError:
        return False

    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def needs_password_rehash(password_hash):
    return _hasher.check_needs_rehash(password_hash)
