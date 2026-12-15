"""
User storage (MongoDB ``users`` collection).

Accounts are created by an admin, or bootstrapped at startup from
environment variables (ADMIN_EMAIL/ADMIN_PASSWORD, and optionally a public
DEMO_EMAIL/DEMO_PASSWORD reviewer account for the hosted demo), or by self
sign-up (ALLOW_SIGNUP, role from SIGNUP_ROLE, rate-limited per IP). Sign-up
only ever creates new accounts: it can never reset an existing password.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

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
    cursor = get_database()[USERS_COLLECTION].find({}, {"password_hash": 0}).sort("email", ASCENDING)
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
