"""
User storage (MongoDB ``users`` collection).

Accounts are created by an admin, or bootstrapped at startup from
environment variables (ADMIN_EMAIL/ADMIN_PASSWORD, and optionally a public
DEMO_EMAIL/DEMO_PASSWORD reviewer account for the hosted demo), or by self
sign-up (ALLOW_SIGNUP, role from SIGNUP_ROLE, rate-limited per IP). Sign-up
only ever creates new accounts: it can never reset an existing password.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from pymongo import ASCENDING, IndexModel

from app.core.config import settings
from app.core.database import get_database
from app.core.security import hash_password, verify_password
from app.models.user import Role, UserPublic

logger = logging.getLogger("nexora.auth")

USERS_COLLECTION = "users"


def _normalize(email: str) -> str:
    return email.strip().lower()


async def ensure_user_indexes() -> None:
    await get_database()[USERS_COLLECTION].create_indexes(
        [IndexModel([("email", ASCENDING)], unique=True)]
    )


async def upsert_user(email: str, password: str, role: Role) -> UserPublic:
    """Create the account, or reset its password and role."""
    email = _normalize(email)
    now = datetime.now(timezone.utc)
    await get_database()[USERS_COLLECTION].update_one(
        {"email": email},
        {
            "$set": {"password_hash": hash_password(password), "role": role.value},
            "$setOnInsert": {"email": email, "created_at": now},
        },
        upsert=True,
    )
    user = await get_user(email)
    assert user is not None
    return user


async def create_user(email: str, password: str, role: Role) -> UserPublic | None:
    """Create a new account; None if the email is already taken (nothing changes)."""
    email = _normalize(email)
    result = await get_database()[USERS_COLLECTION].update_one(
        {"email": email},
        {
            "$setOnInsert": {
                "email": email,
                "password_hash": hash_password(password),
                "role": role.value,
                "created_at": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )
    if result.upserted_id is None:
        return None
    return await get_user(email)


async def get_user(email: str) -> UserPublic | None:
    doc = await get_database()[USERS_COLLECTION].find_one({"email": _normalize(email)})
    return UserPublic(email=doc["email"], role=Role(doc["role"]), created_at=doc.get("created_at")) if doc else None


async def authenticate(email: str, password: str) -> UserPublic | None:
    """The user if the password matches, else None (same answer for unknown emails)."""
    doc = await get_database()[USERS_COLLECTION].find_one({"email": _normalize(email)})
    if doc is None:
        # Hash anyway so response time does not reveal which emails exist.
        verify_password(password, hash_password("timing-equalizer"))
        return None
    if not verify_password(password, doc.get("password_hash", "")):
        return None
    return UserPublic(email=doc["email"], role=Role(doc["role"]), created_at=doc.get("created_at"))


async def list_users() -> list[UserPublic]:
    cursor = get_database()[USERS_COLLECTION].find(
        {}, {"password_hash": 0, "reset_token_hash": 0, "reset_expires_at": 0}
    ).sort("email", ASCENDING)
    return [
        UserPublic(email=d["email"], role=Role(d["role"]), created_at=d.get("created_at"))
        async for d in cursor
    ]


async def bootstrap_users() -> list[str]:
    """Create/refresh the admin and demo accounts named in the environment."""
    created: list[str] = []
    pairs = [
        (settings.admin_email, settings.admin_password, Role.ADMIN),
        (settings.demo_email, settings.demo_password, Role.REVIEWER),
    ]
    for email, password, role in pairs:
        if email and password:
            await upsert_user(email, password, role)
            created.append(f"{_normalize(email)} ({role.value})")
    return created


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def start_password_reset(email: str) -> str | None:
    """A one-time reset token for this account, or None if there is no such account.

    Only the token's SHA-256 is stored, so a database leak does not leak
    working reset links. A new request replaces any earlier token.
    """
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.password_reset_minutes)
    result = await get_database()[USERS_COLLECTION].update_one(
        {"email": _normalize(email)},
        {"$set": {"reset_token_hash": _token_hash(token), "reset_expires_at": expires}},
    )
    return token if result.matched_count else None


async def finish_password_reset(token: str, new_password: str) -> UserPublic | None:
    """Set the new password if the token is valid and unexpired; it then stops working."""
    doc = await get_database()[USERS_COLLECTION].find_one_and_update(
        {"reset_token_hash": _token_hash(token), "reset_expires_at": {"$gt": datetime.now(timezone.utc)}},
        {
            "$set": {"password_hash": hash_password(new_password)},
            "$unset": {"reset_token_hash": "", "reset_expires_at": ""},
        },
    )
    if doc is None:
        return None
    return UserPublic(email=doc["email"], role=Role(doc["role"]), created_at=doc.get("created_at"))
