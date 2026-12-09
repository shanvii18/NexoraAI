"""
Password hashing and JWT access tokens.

Passwords: scrypt from Python's standard library (memory-hard, recommended by
OWASP alongside Argon2 and bcrypt), with a random 16-byte salt per password.
Stored as ``scrypt$<n>$<r>$<p>$<salt b64>$<hash b64>`` so the cost can be
raised later without breaking existing hashes.

Tokens: signed JWTs (HS256, PyJWT) carrying the user's email and role, valid
for ``jwt_expiry_minutes``. The server keeps no session state.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from app.core.config import settings

SCRYPT_N = 2**14  # CPU/memory cost: ~16 MB and ~50 ms per hash
SCRYPT_R = 8
SCRYPT_P = 1
JWT_ALGORITHM = "HS256"
MIN_SECRET_LENGTH = 32


class TokenError(Exception):
    """The token is missing, malformed, expired or not signed by us."""


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def hash_password(password: str) -> str:
    """Hash a password with a fresh random salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time check of a password against a stored hash."""
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def check_secret() -> None:
    """Refuse to run with auth on and a missing or short signing secret."""
    if settings.auth_enabled and len(settings.jwt_secret or "") < MIN_SECRET_LENGTH:
        raise RuntimeError(
            f"AUTH_ENABLED=true needs JWT_SECRET of at least {MIN_SECRET_LENGTH} characters. "
            'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )


def create_access_token(email: str, role: str, minutes: int | None = None) -> str:
    """Signed token for one user, expiring after ``minutes``."""
    now = datetime.now(timezone.utc)
    claims = {
        "sub": email,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=minutes or settings.jwt_expiry_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret or "", algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify signature and expiry; return the claims."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret or "",
            algorithms=[JWT_ALGORITHM],  # never trust the token's own "alg" header
            options={"require": ["sub", "role", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Session expired. Please sign in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("Invalid token.") from exc
    return claims
