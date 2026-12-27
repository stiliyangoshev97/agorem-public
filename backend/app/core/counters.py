"""Shared atomic counters: Redis-backed when REDIS_URL is set, in-memory otherwise (dev/single-worker).

The one place the multi-worker-safe counters live. Its consumer is the global daily LLM-spend counter
(`core/llm_budget`), `llm:spend:{YYYY-MM-DD}`, reserve+reconcile.
Redis gives a real atomic INCRBY + key TTL across workers. With no Redis (local dev — none installed)
an in-memory dict is the fallback: correct for a single process, self-trimming only via `reset()`
(date/session-scoped keys do not grow unbounded in practice). Counts never read below zero. The
`redis` import is lazy, so the app boots and the smokes run without Redis present.
"""

from __future__ import annotations

import logging
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)


class _InMemoryCounters:
    """Single-process fallback. TTL is accepted but not enforced (dev only); `reset()` clears all."""

    mode = "memory"

    def __init__(self) -> None:
        self._store: dict[str, int] = {}

    async def incrby(self, key: str, amount: int, ttl_seconds: int) -> int:  # noqa: ARG002 — ttl dev-noop
        new = max(0, self._store.get(key, 0) + amount)
        self._store[key] = new
        return new

    async def get(self, key: str) -> int:
        return max(0, self._store.get(key, 0))

    def reset(self) -> None:
        self._store.clear()


class _RedisCounters:
    """Redis-backed atomic counters (multi-worker safe). Lazy client; refreshes each key's TTL."""

    mode = "redis"

    def __init__(self, url: str) -> None:
        import redis.asyncio as aioredis  # lazy — only when REDIS_URL is configured

        self._client = aioredis.from_url(url, decode_responses=True)

    async def incrby(self, key: str, amount: int, ttl_seconds: int) -> int:
        new = int(await self._client.incrby(key, amount))
        if new < 0:  # a reconcile-down should never cross zero; clamp defensively
            await self._client.set(key, 0)
            new = 0
        await self._client.expire(key, ttl_seconds)
        return new

    async def get(self, key: str) -> int:
        raw = await self._client.get(key)
        return max(0, int(raw)) if raw is not None else 0

    def reset(self) -> None:  # smokes run in-memory; never flush a real Redis
        logger.warning("counters.reset() is a no-op on the Redis backend")


_backend: Any | None = None


def get_counters() -> Any:
    """Return the per-process counter backend (Redis if REDIS_URL set, else in-memory)."""
    global _backend
    if _backend is None:
        url = get_settings().redis_url
        if url:
            logger.info("Counters: Redis backend")
            _backend = _RedisCounters(url)
        else:
            logger.warning("REDIS_URL not set — using in-memory counters (dev/single-worker only).")
            _backend = _InMemoryCounters()
    return _backend


def set_counters_backend(backend: Any) -> None:
    """Override the backend (smoke scripts inject a deterministic in-memory counter)."""
    global _backend
    _backend = backend


def reset_counters() -> None:
    """Clear the in-memory store (smoke scripts call this for a clean run)."""
    backend = get_counters()
    if hasattr(backend, "reset"):
        backend.reset()


async def incrby(key: str, amount: int, *, ttl_seconds: int) -> int:
    """Atomically add `amount` to `key` (refreshing its TTL); return the new value (never below 0)."""
    return await get_counters().incrby(key, amount, ttl_seconds)


async def get(key: str) -> int:
    """Read the current value of `key` (0 if unset; never below 0)."""
    return await get_counters().get(key)
