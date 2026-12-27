"""Per-verified-email/day report-generation cap (Feature 4.1 / Security §2f backstop).

A Security-feature control, NOT the cost wall (the cost wall is Turnstile + IP/session limits + the
global daily LLM-spend kill-switch). The counter is keyed only on a hashed, already-verified email,
so it is no enumeration oracle. On breach the service re-serves the latest report (never a 429).

In-memory day counter (dev/single-worker placeholder). The daily LLM-spend counter has a Redis backend
(`core/counters`), but this per-email/day cap does NOT yet: it is a process-local dict, so a multi-worker
deployment would count per process. Swap it for a Redis counter before scaling past one worker.
"""

from __future__ import annotations

import hashlib
from datetime import date

DEFAULT_DAILY_REPORT_CAP = 5

# Keyed by f"{ISO date}:{sha256(lower(email))}". Process-local; needs a Redis backend before multi-worker.
_counts: dict[str, int] = {}


def _key(email: str) -> str:
    digest = hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()
    return f"{date.today().isoformat()}:{digest}"


def reserve_report_slot(email: str, *, cap: int = DEFAULT_DAILY_REPORT_CAP) -> bool:
    """Count one report for this verified email today; return True if within `cap`, False on breach.

    First `cap` calls in a day return True; the next returns False without incrementing further
    (mirrors `redis.incr(...) <= cap`). The caller re-serves the latest report on a False.
    """
    key = _key(email)
    current = _counts.get(key, 0)
    if current >= cap:
        return False
    _counts[key] = current + 1
    return True


def reset() -> None:
    """Clear the counter (smoke scripts call this for a clean run)."""
    _counts.clear()
