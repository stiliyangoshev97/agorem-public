"""Shared FastAPI dependencies: DB session, the authenticated identity/user, and the operator guard.

`get_current_identity` reads the `Authorization: Bearer` token (no DB); `get_current_user` additionally
loads the User ORM (the auth feature created the table). Protected routes depend on `get_current_user`;
the operator guard stays identity-only (allowlist by email) so `/admin` works before any user row is required.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.exceptions import ForbiddenException, NotAuthenticatedException
from app.core.security import bearer_token_from_request, decode_session_token
from app.db.models.user import User
from app.db.session import get_async_session  # re-exported for convenience

__all__ = [
    "get_async_session",
    "AuthIdentity",
    "get_current_identity",
    "get_optional_identity",
    "get_current_user",
    "get_current_user_any_status",
    "get_current_operator",
]


@dataclass(frozen=True)
class AuthIdentity:
    """The verified identity carried in the bearer token."""

    id: uuid.UUID
    email: str


def get_current_identity(request: Request) -> AuthIdentity:
    """Decode the `Authorization: Bearer` token into an AuthIdentity, or raise 401."""
    token = bearer_token_from_request(request)
    if not token:
        raise NotAuthenticatedException("No session")
    payload = decode_session_token(token)
    if not payload or "sub" not in payload:
        raise NotAuthenticatedException("Invalid session")
    try:
        user_id = uuid.UUID(payload["sub"])
    except (ValueError, TypeError) as exc:
        raise NotAuthenticatedException("Invalid session") from exc
    return AuthIdentity(id=user_id, email=payload.get("email", ""))


def get_optional_identity(request: Request) -> AuthIdentity | None:
    """Decode the bearer token if present, else return None (never raises).

    For endpoints that behave differently when signed in but stay open to anonymous visitors
    (the diagnostic start + verify): a valid token links the work to the account, no token is fine.
    """
    if not bearer_token_from_request(request):
        return None
    try:
        return get_current_identity(request)
    except NotAuthenticatedException:
        return None


async def get_current_user_any_status(
    identity: AuthIdentity = Depends(get_current_identity),
    session: AsyncSession = Depends(get_async_session),
) -> User:
    """Load the signed-in User from the bearer-token identity (no active-status gate), or 401 if the row is gone.

    Used ONLY by GET /me, so a DEACTIVATED user can still load their account page and read the
    deactivation banner. Every other authenticated route uses `get_current_user`, which adds the gate.
    """
    user = await session.scalar(select(User).where(User.id == identity.id))
    if user is None:
        raise NotAuthenticatedException("No such user")
    return user


async def get_current_user(
    user: User = Depends(get_current_user_any_status),
) -> User:
    """The signed-in User, refused (403 `account_deactivated`) if the account has been deactivated.

    `is_active` is re-read from the DB on every request (the token is signature-only and carries no
    status), so an operator deactivation takes effect on the user's very next request, without waiting
    for the 30-day session token to expire, the same revocation model as the operator allowlist.
    """
    if not user.is_active:
        raise ForbiddenException("Your account has been deactivated.", code="account_deactivated")
    return user


def is_operator_email(email: str | None) -> bool:
    """True when an email is on the ADMIN_EMAILS allowlist (re-read from config). The pure check behind
    the operator guard, reused where only an email is at hand (the maintenance gate, the site config)."""
    e = (email or "").strip().lower()
    return bool(e) and e in get_settings().admin_email_list


async def get_current_operator(
    user: User = Depends(get_current_user),
) -> User:
    """Operator guard: run get_current_user, then assert the email is on the ADMIN_EMAILS allowlist.

    The allowlist (the authority) is evaluated per request against the loaded config, not baked into the
    session token, so revocation never waits for the token to expire and the stale `users.is_operator`
    flag is never trusted. Note the config is process-level: changing ADMIN_EMAILS in the environment
    takes effect on the next process restart (the app does not re-read the OS env per request). Returns
    the operator User so admin routes can attribute writes (e.g. who performed an account deactivation). A
    non-operator gets a constant-shape 403 that hints nothing about an admin surface existing.
    """
    if user.email.strip().lower() not in get_settings().admin_email_list:
        raise ForbiddenException("Not available")
    return user
