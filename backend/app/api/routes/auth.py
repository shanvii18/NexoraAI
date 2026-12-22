"""Sign-in and user management: /api/auth/*."""

from __future__ import annotations

import html

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request

from app.api.deps import optional_user, require_role
from app.core.config import settings
from app.core.rate_limit import rate_limit
from app.core.security import create_access_token
from app.models.user import (
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
    Role,
    SignupRequest,
    TokenResponse,
    UserCreate,
    UserPublic,
)
from app.services import mailer, users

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


RESET_SENT = "If an account exists for that email, a reset link is on its way. Check your inbox and spam folder."


def _frontend_base(request: Request) -> str | None:
    """Where the reset link should open: FRONTEND_URL, else the caller's Origin if trusted."""
    if settings.frontend_url:
        return settings.frontend_url.rstrip("/")
    origin = request.headers.get("origin", "").rstrip("/")
    return origin if origin in settings.cors_origin_list else None


async def _email_reset_link(email: str, link: str) -> None:
    minutes = settings.password_reset_minutes
    safe = html.escape(link, quote=True)
    await mailer.send_email(
        email,
        "Reset your NEXORA password",
        f"Someone asked to reset the password for {email} on NEXORA.\n\n"
        f"Open this link to choose a new password (it works once, for {minutes} minutes):\n{link}\n\n"
        "If it wasn't you, ignore this email: your password stays the same.",
        f"<p>Someone asked to reset the password for <b>{html.escape(email)}</b> on NEXORA.</p>"
        f'<p><a href="{safe}" style="display:inline-block;padding:10px 18px;background:#4f46e5;'
        f'color:#fff;border-radius:8px;text-decoration:none">Choose a new password</a></p>'
        f"<p>The link works once, for {minutes} minutes. If it wasn't you, ignore this email: "
        "your password stays the same.</p>",
    )


@router.post(
    "/forgot-password",
    status_code=202,
    dependencies=[Depends(_auth_on), Depends(rate_limit("reset", "rate_limit_reset_per_hour", 3600))],
)
async def forgot_password(
    body: ForgotPasswordRequest, request: Request, background: BackgroundTasks
) -> dict[str, str]:
    """Email a one-time reset link. Same answer whether or not the account exists."""
    if not mailer.mail_configured():
        raise HTTPException(status_code=503, detail="Password reset by email is not set up on this server.")
    base = _frontend_base(request)
    if base is None:
        raise HTTPException(status_code=400, detail="Open the reset page from the NEXORA website.")
    token = await users.start_password_reset(body.email)
    if token is not None:
        # Sent after the response, so timing does not reveal which emails have accounts.
        background.add_task(_email_reset_link, body.email.strip().lower(), f"{base}/reset-password?token={token}")
    return {"detail": RESET_SENT}


@router.post(
    "/reset-password",
    response_model=TokenResponse,
    dependencies=[Depends(_auth_on), Depends(rate_limit("reset-token", "rate_limit_login_per_minute", 60))],
)
async def reset_password(body: ResetPasswordRequest) -> TokenResponse:
    """Set a new password with the emailed token, then sign straight in."""
    user = await users.finish_password_reset(body.token, body.password)
    if user is None:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired. Ask for a new one.")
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
