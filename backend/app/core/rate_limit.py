"""Rate limiting (slowapi). Redis-backed when REDIS_URL is set, in-memory otherwise (dev/single-worker)."""

from __future__ import annotations

import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import get_settings
from app.core.security import bearer_token_from_request, decode_session_token

logger = logging.getLogger(__name__)
_settings = get_settings()

# Tier strings — endpoints pick the right one. Tune in operation (SPEC Security §2f).
RATE_LIMIT_DEFAULT = "60/minute"
RATE_LIMIT_AUTH = "5/minute"     # code/link requests (IP-keyed); also timing-equalised
RATE_LIMIT_LLM = "10/minute"     # diagnostic answer / product run
RATE_LIMIT_LLM_START = "5/minute"  # start a diagnostic
RATE_LIMIT_DIAGNOSTIC_WISH = "10/hour"  # per-user cap on the one-shot diagnostic wish-box (auth + owner-checked, once per session)
RATE_LIMIT_CREDITS_TOPUP = "10/minute"      # per-IP burst on POST /credits/topup (Security §2f)
RATE_LIMIT_CREDITS_TOPUP_DAILY = "20/day"   # per-user daily cap on POST /credits/topup (Security §2f)
RATE_LIMIT_WEBHOOK_EXEMPT = "1000/minute"  # Stripe webhook — protected by signature, not rate
RATE_LIMIT_SIGN = "10/minute"    # signing (token + self): rare; bounds abuse atop the 256-bit token
RATE_LIMIT_AGREEMENT_ACTION = "10/minute"  # AI Agreements upload + paid evaluation (LLM-triggering)
RATE_LIMIT_AGREEMENT_SEND_DAILY = "30/day"  # per-user daily cap on emailing a signed copy (bounds fan-out)
RATE_LIMIT_FEEDBACK = "10/hour"  # per-user burst cap on submitting feedback / problem reports (bounds the channel)
RATE_LIMIT_FEEDBACK_DAILY = "20/day"  # per-user daily cap, stacked atop the hourly one (across both kinds)
RATE_LIMIT_KNOWLEDGE_ASK = "20/minute"     # public ask (owner pays); Turnstile + per-assistant cap + kill-switch also bound it
RATE_LIMIT_KNOWLEDGE_UNLOCK = "10/minute"  # room-password attempts (anti-brute-force, atop the timing floor)
RATE_LIMIT_KNOWLEDGE_EMBED = "20/minute"   # owner add/replace source (embedding, LLM-triggering)
RATE_LIMIT_INVOICES_READ = "10/minute"     # Invoices to Spreadsheet confirm-to-read + add-field (vision, LLM-triggering); Turnstile + per-document charge + kill-switch also bound it
# (0063) The Invoices email-send daily cap is now the operator-tunable app_setting `invoices_email_daily_max`,
# enforced service-side via core/counters; the per-minute RATE_LIMIT_DEFAULT backstop stays on the route.


def request_identifier(request: Request) -> str:
    """Key limits by the authenticated user when present, else the client IP.

    Reads the JWT from the `Authorization: Bearer` header (the session is a bearer token, not a cookie),
    so authenticated requests are keyed per user; an absent or invalid token falls back to the IP.
    """
    token = bearer_token_from_request(request)
    if token:
        payload = decode_session_token(token)
        if payload and "sub" in payload:
            return f"user:{payload['sub']}"
    return f"ip:{get_remote_address(request)}"


if not _settings.redis_url:
    logger.warning("REDIS_URL not set — using in-memory rate limiting (dev/single-worker only).")

limiter = Limiter(
    key_func=request_identifier,
    storage_uri=_settings.redis_url or "memory://",
    default_limits=[],  # opt-in per route
)


def rate_limit_exceeded_handler(_: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Return a calm 429 with Retry-After (no internals)."""
    return JSONResponse(
        status_code=429,
        content={"error": "rate_limited", "detail": "You're going a little fast. Try again in a moment."},
        headers={"Retry-After": "60"},
    )
