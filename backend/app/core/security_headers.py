"""Security-headers middleware (CSP, HSTS, nosniff, frame-ancestors, referrer, permissions)."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings

# Allow Stripe + Cloudflare Turnstile to load/connect; nothing else off-origin.
# worker-src is explicit (not left to the script-src fallback) so the same-origin, Vite-bundled pdf.js
# worker the AI Agreements signing view loads is deterministic; `blob:` covers pdf.js's blob-worker
# fallback path on some browsers. The worker is same-origin-derived; object-src stays 'none'.
_CSP = (
    "default-src 'self'; "
    "script-src 'self' https://challenges.cloudflare.com https://js.stripe.com; "
    "worker-src 'self' blob:; "
    "frame-src https://challenges.cloudflare.com https://js.stripe.com https://checkout.stripe.com; "
    "connect-src 'self' https://challenges.cloudflare.com https://api.stripe.com; "
    "img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; "
    "font-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach a strict, consistent set of security headers to every response."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", _CSP)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if get_settings().is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response
