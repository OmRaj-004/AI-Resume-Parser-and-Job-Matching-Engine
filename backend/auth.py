"""
Admin authentication: password hashing, sessions and FastAPI dependencies.

Design notes
------------
* Passwords are verified against a PBKDF2-HMAC-SHA256 hash with a per-password
  salt. Plaintext passwords are supported via config for local development, but
  a hash is preferred and :func:`describe_config` reports which is in use.
* Session tokens are generated with :mod:`secrets` and only their **SHA-256
  digest** is stored. A leaked database therefore cannot be replayed as a
  valid session cookie.
* Comparisons use :func:`hmac.compare_digest` to avoid timing side channels.
* Failed logins are rate limited per client IP with a temporary lockout.

Run ``python -m backend.auth`` to print a hash suitable for
``ARM_ADMIN_PASSWORD_HASH``.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple

from . import config

logger = logging.getLogger(__name__)

_HASH_PREFIX = "pbkdf2_sha256"
_ALGORITHM = "sha256"


# --------------------------------------------------------------------------
# Password hashing
# --------------------------------------------------------------------------


def hash_password(password: str, salt: Optional[bytes] = None, iterations: Optional[int] = None) -> str:
    """
    Return a self-describing PBKDF2 hash.

    Format: ``pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>``

    Storing the iteration count alongside the hash means the work factor can be
    raised later without invalidating existing hashes.
    """
    if not password:
        raise ValueError("Password must not be empty")

    salt = salt or secrets.token_bytes(16)
    iterations = iterations or config.PBKDF2_ITERATIONS
    digest = hashlib.pbkdf2_hmac(_ALGORITHM, password.encode("utf-8"), salt, iterations)
    return f"{_HASH_PREFIX}${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Verify ``password`` against a hash produced by :func:`hash_password`."""
    if not password or not stored:
        return False

    try:
        algorithm, iterations, salt_hex, hash_hex = stored.split("$")
        if algorithm != _HASH_PREFIX:
            return False
        expected = bytes.fromhex(hash_hex)
        salt = bytes.fromhex(salt_hex)
        candidate = hashlib.pbkdf2_hmac(
            _ALGORITHM, password.encode("utf-8"), salt, int(iterations)
        )
    except (ValueError, AttributeError):
        # Malformed stored hash - fail closed rather than raising.
        logger.warning("Stored password hash is malformed; rejecting login.")
        return False

    return hmac.compare_digest(candidate, expected)


def get_stored_hash() -> str:
    """
    The configured admin password hash.

    Prefers ``ARM_ADMIN_PASSWORD_HASH``; otherwise derives a hash from the
    plaintext development password. Derived once and cached so repeated logins
    do not pay the PBKDF2 cost twice.
    """
    global _derived_hash
    if config.ADMIN_PASSWORD_HASH:
        return config.ADMIN_PASSWORD_HASH
    if _derived_hash is None:
        _derived_hash = hash_password(config.ADMIN_PASSWORD)
    return _derived_hash


_derived_hash: Optional[str] = None


def describe_config() -> dict:
    """Report the authentication setup for the health endpoint."""
    return {
        "admin_id": config.ADMIN_ID,
        "method": "pbkdf2_sha256",
        "uses_hashed_password": bool(config.ADMIN_PASSWORD_HASH),
        "default_password_in_use": config.USING_DEFAULT_ADMIN_PASSWORD,
        "session_ttl_minutes": config.ADMIN_SESSION_TTL_MINUTES,
        "api_locked_down": config.REQUIRE_AUTH_FOR_API,
        "max_login_attempts": config.LOGIN_MAX_ATTEMPTS,
    }


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------


def new_session_token() -> str:
    """Return a fresh, high-entropy session token."""
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    """SHA-256 digest stored in place of the raw token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    """Timing-safe string comparison."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


# --------------------------------------------------------------------------
# Login rate limiting
# --------------------------------------------------------------------------


class RateLimiter:
    """Per-client failed-attempt counter with a fixed lockout window."""

    def __init__(self, max_attempts: int, lockout_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.lockout_seconds = lockout_seconds
        self._lock = threading.Lock()
        # client key -> (failure count, window start)
        self._failures: Dict[str, Tuple[int, float]] = {}

    def is_locked(self, key: str) -> bool:
        now = time.time()
        with self._lock:
            entry = self._failures.get(key)
            if entry is None:
                return False
            count, started = entry
            if now - started >= self.lockout_seconds:
                # Window elapsed: forget the history.
                self._failures.pop(key, None)
                return False
            return count >= self.max_attempts

    def remaining_attempts(self, key: str) -> int:
        now = time.time()
        with self._lock:
            entry = self._failures.get(key)
            if entry is None:
                return self.max_attempts
            count, started = entry
            if now - started >= self.lockout_seconds:
                return self.max_attempts
            return max(0, self.max_attempts - count)

    def lockout_seconds_remaining(self, key: str) -> int:
        now = time.time()
        with self._lock:
            entry = self._failures.get(key)
            if entry is None:
                return 0
            _count, started = entry
            return max(0, int(self.lockout_seconds - (now - started)))

    def record_failure(self, key: str) -> None:
        now = time.time()
        with self._lock:
            count, started = self._failures.get(key, (0, now))
            if now - started >= self.lockout_seconds:
                count, started = 0, now
            self._failures[key] = (count + 1, started)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def purge_expired(self) -> None:
        """Drop expired windows so the map cannot grow without bound."""
        now = time.time()
        with self._lock:
            for key in [
                key
                for key, (_count, started) in self._failures.items()
                if now - started >= self.lockout_seconds
            ]:
                self._failures.pop(key, None)


rate_limiter = RateLimiter(config.LOGIN_MAX_ATTEMPTS, config.LOGIN_LOCKOUT_SECONDS)


# --------------------------------------------------------------------------
# Session helpers (database-backed)
# --------------------------------------------------------------------------


def create_session(session, admin_id: str, ip: str = "", user_agent: str = ""):
    """Create a session row and return ``(raw_token, record)``."""
    from .database import AdminSession

    token = new_session_token()
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=config.ADMIN_SESSION_TTL_MINUTES
    )

    record = AdminSession(
        token_digest=token_digest(token),
        admin_id=admin_id,
        expires_at=expires_at,
        ip=ip[:64],
        user_agent=user_agent[:255],
    )
    session.add(record)
    session.flush()
    return token, record


def resolve_session(session, token: Optional[str]):
    """Return the session record for a raw token, or ``None`` if unusable."""
    from .database import AdminSession

    if not token:
        return None

    record = (
        session.query(AdminSession)
        .filter(AdminSession.token_digest == token_digest(token))
        .first()
    )
    if record is None or record.revoked:
        return None

    expires_at = record.expires_at
    if expires_at is not None:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            return None

    return record


def revoke_session(session, token: Optional[str]) -> bool:
    """
    Revoke a single session.

    Returns True only when this call performed the revocation, so the function
    is safe to call twice.
    """
    from .database import AdminSession

    if not token:
        return False

    record = (
        session.query(AdminSession)
        .filter(AdminSession.token_digest == token_digest(token))
        .first()
    )
    if record is None or record.revoked:
        return False

    record.revoked = True
    return True


def purge_expired_sessions(session) -> int:
    """Delete expired or revoked session rows. Returns the count removed."""
    from .database import AdminSession

    now = datetime.now(timezone.utc)
    rows = session.query(AdminSession).filter(AdminSession.revoked.is_(True)).all()
    expired = (
        session.query(AdminSession)
        .filter(
            AdminSession.expires_at.isnot(None),
            AdminSession.expires_at <= now,
        )
        .all()
    )

    removed = 0
    for record in {id(row): row for row in rows + expired}.values():
        session.delete(record)
        removed += 1

    return removed


# --------------------------------------------------------------------------
# Credential check
# --------------------------------------------------------------------------


def authenticate(admin_id: str, password: str) -> bool:
    """
    Validate credentials.

    Both the id and the password are checked even when the id is wrong, so the
    response time does not reveal whether a given account exists.
    """
    id_ok = constant_time_equals(admin_id or "", config.ADMIN_ID)
    password_ok = verify_password(password or "", get_stored_hash())
    return id_ok and password_ok


# --------------------------------------------------------------------------
# CLI: print a hash for configuration
# --------------------------------------------------------------------------

if __name__ == "__main__":  # pragma: no cover
    import getpass
    import sys

    print("Generate an admin password hash for ARM_ADMIN_PASSWORD_HASH\n")

    if len(sys.argv) > 1 and sys.argv[1] == "--generate":
        password = getpass.getpass("New admin password: ")
        if getpass.getpass("Confirm: ") != password:
            sys.exit("Passwords did not match.")
        print(f"\n{hash_password(password)}")
    else:
        print("Current configuration:")
        for key, value in describe_config().items():
            print(f"  {key:26} {value}")
        print("\nRun:  python -m backend.auth --generate")