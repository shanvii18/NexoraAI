"""Sign-in and user management: /api/auth/*."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import optional_user, require_role
from app.core.config import settings
from app.core.rate_limit import rate_limit
from app.core.security import create_access_token
from app.models.user import LoginRequest, Role, SignupRequest, TokenResponse, UserCreate, UserPublic
from app.services import users

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _auth_on() -> None:
    if not settings.auth_enabled:
        raise HTTPException(status_code=404, detail="Authentication is not enabled on this server.")


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(_auth_on), Depends(rate_limit("login", "rate_limit_login_per_minute", 60))],
)
async def login(request: LoginRequest) -> TokenResponse:
    """Exchange email + password for a bearer token."""
    user = await users.authenticate(request.email, request.password)
    if user is None:
        # One message for unknown email and wrong password: no account probing.
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    return _token_for(user)


def _token_for(user: UserPublic) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.email, user.role.value),
        expires_in=settings.jwt_expiry_minutes * 60,
        user=user,
    )


@router.post(
    "/signup",
    response_model=TokenResponse,
    status_code=201,
    dependencies=[Depends(_auth_on), Depends(rate_limit("signup", "rate_limit_signup_per_hour", 3600))],
)
async def signup(request: SignupRequest) -> TokenResponse:
    """Create an account and sign straight in. Never touches an existing account."""
    if not settings.allow_signup:
        raise HTTPException(status_code=403, detail="New accounts are not open on this server.")
    try:
        role = Role(settings.signup_role)
    except ValueError:
        role = Role.VIEWER
    if role == Role.ADMIN:  # never hand out admin through a public form
        role = Role.REVIEWER
    user = await users.create_user(request.email, request.password, role)
    if user is None:
        raise HTTPException(status_code=409, detail="An account with this email already exists. Sign in instead.")
    return _token_for(user)


@router.get("/me", response_model=UserPublic, dependencies=[Depends(_auth_on)])
async def me(user: UserPublic | None = Depends(optional_user)) -> UserPublic:
    """Who the token belongs to (the UI calls this to restore a session)."""
    if user is None:
        raise HTTPException(status_code=401, detail="Not signed in.")
    return user


@router.get("/users", response_model=list[UserPublic], dependencies=[Depends(_auth_on)])
async def list_all_users(_: UserPublic | None = Depends(require_role(Role.ADMIN))) -> list[UserPublic]:
    return await users.list_users()


@router.post("/users", response_model=UserPublic, status_code=201, dependencies=[Depends(_auth_on)])
async def create_user(
    request: UserCreate, _: UserPublic | None = Depends(require_role(Role.ADMIN))
) -> UserPublic:
    """Create an account or reset an existing one's password and role (admin only)."""
    return await users.upsert_user(request.email, request.password, request.role)
