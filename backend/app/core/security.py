"""Auth primitives: bcrypt hashing for OTP/link secrets, JWT session tokens, cookie helpers."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Request

from app.config import get_settings

_settings = get_settings()
_JWT_ALG = "HS256"
_BCRYPT_ROUNDS = 10


# ── Secret hashing (OTP codes, magic-link tokens) ──
def hash_secret(plaintext: str) -> str:
    """Hash a short-lived secret (OTP code / link token). Store only the hash."""
    return bcrypt.hashpw(plaintext.encode(), bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)).decode()


def verify_secret(plaintext: str, hashed: str) -> bool:
    """Constant-time compare a plaintext secret against its stored hash."""
    try:
        return bcrypt.checkpw(plaintext.encode(), hashed.encode())
    except ValueError:
        return False


# ── JWT session tokens ──
def create_session_token(user_id: uuid.UUID, email: str) -> str:
    """Sign a session JWT carrying the user id + email."""
    now = datetime.now(tz=timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=_settings.session_ttl_days)).timestamp()),
    }
    return jwt.encode(payload, _settings.jwt_secret, algorithm=_JWT_ALG)


def decode_session_token(token: str) -> dict | None:
    """Return the JWT payload, or None if invalid/expired."""
    try:
        return jwt.decode(token, _settings.jwt_secret, algorithms=[_JWT_ALG])
    except jwt.PyJWTError:
        return None


# ── Room pass (Knowledge Assistant): a short-lived bearer the asker's browser holds after unlocking a
# password-gated room. Stateless and versioned: it carries the assistant id + the password_version at
# unlock time, so the moment the owner changes or clears the password (which bumps the version) every
# issued pass stops verifying and everyone is locked out. NOT a session cookie; carried in the request
# body of each ask. ──
_ROOM_PASS_PURPOSE = "room_pass"


def create_room_pass(assistant_id: uuid.UUID, password_version: int, *, ttl_hours: int) -> str:
    """Sign a room pass binding the assistant id + the password version, expiring after ttl_hours."""
    now = datetime.now(tz=timezone.utc)
    payload = {
        "purpose": _ROOM_PASS_PURPOSE,
        "aid": str(assistant_id),
        "pv": int(password_version),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=ttl_hours)).timestamp()),
    }
    return jwt.encode(payload, _settings.jwt_secret, algorithm=_JWT_ALG)


def decode_room_pass(token: str) -> dict | None:
    """Return the room-pass payload if valid, unexpired, and of the room-pass purpose; else None."""
    try:
        payload = jwt.decode(token, _settings.jwt_secret, algorithms=[_JWT_ALG])
    except jwt.PyJWTError:
        return None
    if payload.get("purpose") != _ROOM_PASS_PURPOSE:
        return None
    return payload


# ── Bearer token extraction ──
def bearer_token_from_request(request: Request) -> str | None:
    """Pull the JWT out of the `Authorization: Bearer <token>` header, or None if absent/malformed.

    The session is a bearer token the SPA holds and sends on each request (reversed from an httpOnly
    cookie 2026-07-05, see SPEC Security), so it works across registrable domains on every browser,
    including Safari and iOS, where a third-party cookie is blocked.
    """
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        return None
    token = token.strip()
    return token or None
