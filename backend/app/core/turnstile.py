"""Cloudflare Turnstile verification — called server-side BEFORE any LLM call on public endpoints."""

from __future__ import annotations

import logging

import httpx

from app.config import get_settings
from app.core.exceptions import ForbiddenException

logger = logging.getLogger(__name__)
_SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify_turnstile(token: str | None, *, action: str, remoteip: str | None = None) -> None:
    """Verify a Turnstile token for the expected action, or raise 403.

    In dev (no TURNSTILE_SECRET_KEY) verification is bypassed with a warning. In production it
    fails CLOSED — a missing token or a Cloudflare outage denies the request.
    """
    settings = get_settings()
    if not settings.turnstile_secret_key:
        if settings.is_production:
            raise ForbiddenException("Verification unavailable")
        logger.warning("TURNSTILE_SECRET_KEY not set — bypassing bot check (dev only).")
        return

    if not token:
        raise ForbiddenException("Bot check required")

    payload = {"secret": settings.turnstile_secret_key, "response": token}
    if remoteip:
        payload["remoteip"] = remoteip
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(_SITEVERIFY_URL, data=payload)
            data = resp.json()
    except (httpx.HTTPError, ValueError):
        raise ForbiddenException("Bot check failed")  # fail closed

    if not data.get("success"):
        raise ForbiddenException("Bot check failed")
    # Action binding: a token minted for one surface can't be replayed against another.
    if data.get("action") and data["action"] != action:
        raise ForbiddenException("Bot check failed")
