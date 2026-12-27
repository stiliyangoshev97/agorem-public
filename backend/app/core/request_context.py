"""Per-call correlation context for the llm_usage ledger (hashed IP, user, session).

The diagnostic/info nodes are pure (no DB, no request objects), so they cannot thread an IP or a
user id down to `claude_client.guarded_call`. Instead a service sets this contextvar around the work
it drives; `core/llm_budget` reads it when building each `llm_usage` row. Contextvars persist across
awaits within the same task (and a wrapped background task), so a value set before invoking a graph is
visible to every guarded call that graph makes. Values are loose, GDPR-minimal correlation (the IP is
already hashed by the caller); they never affect enforcement, only the audit row.
"""

from __future__ import annotations

import contextvars
import uuid
from contextlib import contextmanager
from typing import Iterator

_ctx: contextvars.ContextVar[dict] = contextvars.ContextVar("llm_request_ctx", default={})


@contextmanager
def use_request_context(
    *,
    ip_hash: str | None = None,
    user_id: uuid.UUID | None = None,
    session_id: uuid.UUID | None = None,
) -> Iterator[None]:
    """Set the correlation context for the enclosed (sync or async) work, then restore it."""
    token = _ctx.set({"ip_hash": ip_hash, "user_id": user_id, "session_id": session_id})
    try:
        yield
    finally:
        _ctx.reset(token)


def current_context() -> dict:
    """The active correlation context ({} when none set)."""
    return _ctx.get()
