import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore

from app.core.config import get_settings

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

password_hasher = PasswordHasher()
# Limit concurrent Argon2 allocations on the 512 MB instance.
_password_slots = BoundedSemaphore(2)
SESSION_LIFETIME = timedelta(days=7)


def hash_password(password: str) -> str:
    with _password_slots:
        return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        with _password_slots:
            return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def session_expiration(created_at: datetime | None = None) -> datetime:
    return (created_at or utc_now()) + timedelta(hours=get_settings().session_hours)
