"""Background-task helper: spawn long work off the request, track it, and sweep zombies on boot.

Long operations (a heavy product run, diagnostic report generation) run as fire-and-forget tasks so
the request returns fast; status is read via polling or the SSE stream. Each task opens its own
short-lived sessions for state transitions so a poller can observe progress.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

# Live tasks keyed by id (for visibility / future cancellation).
_registry: dict[uuid.UUID, asyncio.Task] = {}


def spawn(job_id: uuid.UUID, work: Callable[[], Awaitable[None]]) -> None:
    """Run `work()` in the background, tracked in the registry; log + clean up on completion."""

    async def _runner() -> None:
        try:
            await work()
        except Exception:  # noqa: BLE001 — background tasks must not crash the loop
            logger.exception("Background job %s failed", job_id)
        finally:
            _registry.pop(job_id, None)

    _registry[job_id] = asyncio.create_task(_runner())


def active_count() -> int:
    """How many background jobs are currently running (should stay bounded)."""
    return len(_registry)


async def sweep_zombies() -> None:
    """Mark stale in-flight rows as failed on startup. Each feature registers its own sweeper.

    Called from the app lifespan before serving traffic; features that have long-running rows
    (product_runs, diagnostic report generation) implement and register their sweep here.
    """
    # Feature sweepers are wired in as those features are built.
    return None
