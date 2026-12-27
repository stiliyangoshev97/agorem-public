"""@fileoverview Sentry error monitoring + tracing for the backend, configured privacy-first.

`init_sentry()` runs once at startup, before the app serves a request. An empty `SENTRY_DSN` disables
the SDK, so dev, CI, and the test suite send nothing and nothing breaks.

What this app holds makes the defaults dangerous, so every risky one is turned off and PROVEN off by
`scripts/verify_sentry_backend.py` (which crashes a token-bearing request and asserts the outbound
envelope is clean). The Sentry quickstart ships `send_default_pii=True`; here it is False, and:

- `include_local_variables=False`. The single biggest leak. With it on, every stack frame carries its
  locals: the `request` object, the raw body, the room token, the signer's name. Measured directly.
- `max_request_body_size="never"`. Bodies are contract text, signature PNGs, and diagnostic answers.
- Integrations are an ALLOWLIST (`auto_enabling_integrations=False` + the five web/DB/HTTP ones whose
  libraries the app already imports at boot), never a denylist. Our prompts are the contract text and the business description;
  the Anthropic/OpenAI/LangChain/LangGraph integrations would attach them as span data, so they must
  never arm. Listing them in `disabled_integrations` would require importing them, and merely importing
  them drags the OpenAI SDK and `langchain.agents` into memory at boot (~35 MB the app otherwise loads
  lazily); the allowlist keeps them both unarmed AND unimported. Errors raised inside an agent still
  report through the normal error path.
- `_scrub_event` redacts the bearer credentials that live in URL paths: `/ask/<token>` (a Knowledge
  Assistant room token) and `/sign/<token>` (a signing link). The FastAPI integration templates the
  transaction name to `{token}`, but `request.url`, breadcrumb URLs, and span descriptions carry the
  real value. Query strings are dropped whole.
"""

from __future__ import annotations

import logging
import re
from typing import Any

import sentry_sdk

from app.config import get_settings

logger = logging.getLogger(__name__)

# Path segments that are bearer credentials rather than identifiers. The negative lookahead leaves an
# already-templated `{token}` untouched so Sentry keeps grouping the transaction, while a real token
# in `request.url` is redacted. `/ask/<t>/unlock` keeps its `/unlock` suffix.
_CREDENTIAL_PATHS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"/ask/(?!\{)[^/?#]+"), "/ask/[redacted]"),
    (re.compile(r"/sign/(?!\{)[^/?#]+"), "/sign/[redacted]"),
]

_URL_KEYS = ("url", "http.url", "http.target", "server.address")


def _scrub_url(value: Any) -> Any:
    """Drop the query and hash, then redact credential path segments."""
    if not isinstance(value, str):
        return value
    out = value.split("#")[0].split("?")[0]
    for pattern, replacement in _CREDENTIAL_PATHS:
        out = pattern.sub(replacement, out)
    return out


def _scrub_event(event: dict[str, Any], _hint: dict[str, Any]) -> dict[str, Any]:
    """Runs on every error and every transaction before it leaves the process."""
    request = event.get("request")
    if isinstance(request, dict):
        if "url" in request:
            request["url"] = _scrub_url(request["url"])
        request.pop("query_string", None)  # room/sign tokens ride here too; nothing here aids debugging

    for crumb in (event.get("breadcrumbs") or {}).get("values", []):
        data = crumb.get("data")
        if isinstance(data, dict):
            for key in _URL_KEYS:
                if isinstance(data.get(key), str):
                    data[key] = _scrub_url(data[key])

    for span in event.get("spans", []):
        if isinstance(span.get("description"), str):
            span["description"] = _scrub_url(span["description"])
        data = span.get("data")
        if isinstance(data, dict):
            for key in _URL_KEYS:
                if isinstance(data.get(key), str):
                    data[key] = _scrub_url(data[key])

    return event


def build_init_kwargs(dsn: str) -> dict[str, Any]:
    """The exact `sentry_sdk.init` kwargs, in one place so the verification script tests the real config
    rather than a copy that could drift. The caller supplies the DSN (and may add a `transport`)."""
    # Imported here, not at module scope: these five only pull libraries the app has already loaded
    # (starlette/fastapi/sqlalchemy/asyncpg, and httpx via core/turnstile), and the no-DSN path (dev,
    # CI, tests) never needs them. Deliberately NOT listed: RedisIntegration (the redis package loads
    # lazily and only when REDIS_URL is set, which the single-worker deploy leaves unset; add it to this
    # list the day Redis actually enters the deployment) and the AI/MCP integrations (see above).
    from sentry_sdk.integrations.asyncpg import AsyncPGIntegration
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.httpx import HttpxIntegration
    from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    settings = get_settings()
    return {
        "dsn": dsn,
        "environment": settings.sentry_environment.strip() or settings.environment,
        "release": settings.sentry_release.strip() or f"{settings.app_name}@0.1.0",
        # Privacy-first: never attach identity, IP, cookies, request bodies, or frame locals.
        "send_default_pii": False,
        "include_local_variables": False,
        "max_request_body_size": "never",
        # Allowlist, never denylist: with auto-enabling OFF, the AI integrations (Anthropic, OpenAI,
        # LangChain, LangGraph) can never arm and their modules are never imported, so a prompt or
        # completion can never become span data AND the OpenAI/LangChain SDKs stay out of memory.
        "auto_enabling_integrations": False,
        "integrations": [
            StarletteIntegration(),
            FastApiIntegration(),
            SqlalchemyIntegration(),
            AsyncPGIntegration(),
            HttpxIntegration(),  # outbound-call breadcrumbs: Turnstile siteverify, the Anthropic API
        ],
        "traces_sample_rate": settings.sentry_traces_sample_rate,
        "before_send": _scrub_event,
        "before_send_transaction": _scrub_event,
    }


def init_sentry() -> bool:
    """Arm Sentry if a DSN is configured. Returns whether it was enabled."""
    settings = get_settings()
    dsn = settings.sentry_dsn.strip()
    if not dsn:
        logger.info("Sentry disabled: SENTRY_DSN is not set")
        return False

    kwargs = build_init_kwargs(dsn)
    sentry_sdk.init(**kwargs)
    logger.info(
        "Sentry enabled (environment=%s, traces=%.2f)",
        kwargs["environment"],
        settings.sentry_traces_sample_rate,
    )
    return True
