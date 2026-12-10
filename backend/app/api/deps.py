"""
Authentication dependencies for routes.

    user: UserPublic | None = Depends(require_role(Role.REVIEWER))

With AUTH_ENABLED=false (local development, tests) every request passes and
the dependency returns None. With it on: no token -> 401, valid token but too
low a role -> 403.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core.security import TokenError, decode_access_token
from app.models.user import Role, UserPublic

_bearer = HTTPBearer(auto_error=False)


async def optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> UserPublic | None:
    """The signed-in user, None if no token was sent; 401 for a bad token."""
    if credentials is None:
        return None
    try:
        claims = decode_access_token(credentials.credentials)
    except TokenError as exc:
        raise HTTPException(
            status_code=401, detail=str(exc), headers={"WWW-Authenticate": "Bearer"}
        ) from exc
    try:
        role = Role(claims["role"])
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid token.") from exc
    return UserPublic(email=claims["sub"], role=role)


def require_role(role: Role) -> Callable[..., Awaitable[UserPublic | None]]:
    """Dependency factory: the user must hold ``role`` (or higher) when auth is on."""

    async def dependency(user: UserPublic | None = Depends(optional_user)) -> UserPublic | None:
        if not settings.auth_enabled:
            return user
        if user is None:
            raise HTTPException(
                status_code=401,
                detail=f"Sign in as a {role.value} to do this.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not user.role.allows(role):
            raise HTTPException(
                status_code=403,
                detail=f"Your role ({user.role.value}) cannot do this; it needs {role.value}.",
            )
        return user

    return dependency
