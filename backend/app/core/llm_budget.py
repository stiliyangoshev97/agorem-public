"""Global daily LLM-spend guard + the append-only `llm_usage` ledger.

The cost wall behind every Claude model call. Reserve-before-call,
reconcile-after, against a day counter (`llm:spend:{YYYY-MM-DD}` — Redis when configured, in-memory in
dev; see `core/counters`). The budget ceiling + manual kill-switch come from `app_settings`
(operator-flippable: `llm_daily_budget_cents`, `llm_kill_switch`), short-cached with a config fallback.

Flow per call:
  reservation = await reserve(feature, model, call_site, billed, estimate_cents, ...)   # raises if blocked
  ...run the model...
  await settle(reservation, input_tokens, output_tokens, actual_cents, status)          # reconcile + ledger row

`billed` is True only for transports that cost real money (Claude `api` mode);
the subscription/fake Claude transports accrue €0 and never move the counter. The kill-switch + the
ceiling precheck are MODE-BLIND (the operator's emergency stop denies every model call). Every call
writes exactly one `llm_usage` row (ok / error / blocked_budget / blocked_killswitch); the daily counter
reconciles against `sum(cost_cents)`. The DB write + the app_settings read are best-effort and isolated
on their own short sessions, so a transient DB issue degrades to the config fallback and never breaks a
model call. Both have injection seams (`set_usage_sink`, `set_guard_provider`) so offline smokes run
without a database.
"""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any, Awaitable, Callable

from app.config import get_settings
from app.core import counters
from app.core.request_context import current_context

logger = logging.getLogger(__name__)

_DAY_TTL_SECONDS = 60 * 60 * 48  # keep the day counter ~2 days, then let it expire
_GUARD_CACHE_TTL = 15.0         # seconds an operator settings change takes to propagate


class LLMBudgetExceeded(Exception):
    """Raised when a model call is denied (daily ceiling hit or the kill-switch is on).

    Services degrade this gracefully into a calm 200 ("the assistant is resting"); it is never a 5xx.
    """


@dataclass
class Reservation:
    feature: str
    model: str
    call_site: str | None
    billed: bool
    reserved_cents: int
    user_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None
    ip_hash: str | None = None


def _day_key() -> str:
    return f"llm:spend:{date.today().isoformat()}"


def hash_ip(remoteip: str | None) -> str | None:
    """GDPR-minimal: store a salted-by-nothing one-way digest, never the raw address."""
    if not remoteip:
        return None
    return hashlib.sha256(remoteip.encode("utf-8")).hexdigest()


# ── guard settings (app_settings → budget ceiling + kill-switch), short-cached ──
_guard_cache: tuple[float, int, bool] | None = None  # (fetched_monotonic, budget_cents, kill_switch)


async def _load_guard_from_db() -> tuple[int, bool]:
    """Read `llm_daily_budget_cents` + `llm_kill_switch` from app_settings; config fallback on any error."""
    settings = get_settings()
    try:
        from sqlalchemy import select

        from app.db.models.app_settings import AppSetting
        from app.db.session import async_session_factory

        async with async_session_factory() as session:
            rows = dict(
                (
                    await session.execute(
                        select(AppSetting.key, AppSetting.value).where(
                            AppSetting.key.in_(("llm_daily_budget_cents", "llm_kill_switch"))
                        )
                    )
                ).all()
            )
        budget = rows.get("llm_daily_budget_cents")
        budget_cents = int(budget) if budget is not None else settings.llm_daily_budget_cents
        kill_switch = rows.get("llm_kill_switch") is True
        return budget_cents, kill_switch
    except Exception as exc:  # noqa: BLE001 — never let a settings read break a model call
        logger.warning("llm_budget: app_settings read failed, using config fallback: %s", exc)
        return settings.llm_daily_budget_cents, False


_guard_provider: Callable[[], Awaitable[tuple[int, bool]]] = _load_guard_from_db


def set_guard_provider(provider: Callable[[], Awaitable[tuple[int, bool]]]) -> None:
    """Override the (budget_cents, kill_switch) source (offline smokes inject a fixed provider)."""
    global _guard_provider, _guard_cache
    _guard_provider = provider
    _guard_cache = None


async def _guard_settings() -> tuple[int, bool]:
    global _guard_cache
    now = time.monotonic()
    if _guard_cache is not None and (now - _guard_cache[0]) < _GUARD_CACHE_TTL:
        return _guard_cache[1], _guard_cache[2]
    budget_cents, kill_switch = await _guard_provider()
    _guard_cache = (now, budget_cents, kill_switch)
    return budget_cents, kill_switch


# ── usage ledger sink (one llm_usage row per call), best-effort + injectable ──
async def _write_usage_to_db(row: dict[str, Any]) -> None:
    try:
        from app.db.models.llm_usage import LlmUsage
        from app.db.session import async_session_factory

        async with async_session_factory() as session:
            session.add(LlmUsage(**row))
            await session.commit()
    except Exception as exc:  # noqa: BLE001 — the model call already happened; logging spend must not fail it
        logger.warning("llm_budget: llm_usage write failed (continuing): %s", exc)


_usage_sink: Callable[[dict[str, Any]], Awaitable[None]] = _write_usage_to_db


def set_usage_sink(sink: Callable[[dict[str, Any]], Awaitable[None]]) -> None:
    """Override the llm_usage writer (offline smokes inject an in-memory recorder)."""
    global _usage_sink
    _usage_sink = sink


async def _record(
    *,
    feature: str,
    model: str,
    call_site: str | None,
    input_tokens: int,
    output_tokens: int,
    cost_cents: int,
    status: str,
    user_id: uuid.UUID | None,
    session_id: uuid.UUID | None,
    ip_hash: str | None,
) -> None:
    await _usage_sink(
        {
            "feature": feature,
            "model": model,
            "call_site": call_site,
            "input_tokens": int(input_tokens or 0),
            "output_tokens": int(output_tokens or 0),
            "cost_cents": max(int(cost_cents or 0), 0),
            "status": status,
            "user_id": user_id,
            "session_id": session_id,
            "ip_hash": ip_hash,
        }
    )


# ── reserve / settle ──
async def reserve(
    *,
    feature: str,
    model: str,
    call_site: str | None = None,
    billed: bool,
    estimate_cents: int,
    user_id: uuid.UUID | None = None,
    session_id: uuid.UUID | None = None,
    ip_hash: str | None = None,
) -> Reservation:
    """Kill-switch + daily-ceiling precheck, then reserve the estimated cost. Raises LLMBudgetExceeded.

    The kill-switch and the ceiling are checked for EVERY call (mode-blind); only a `billed` call moves
    the counter. The reservation is ATOMIC: it adds the estimate to the day counter first, then rolls it
    back and denies if that would breach the ceiling, so concurrent calls can never race past the budget
    (a non-atomic get-then-check-then-incr would let N callers all read an under-budget value and all
    proceed). A blocked call writes a `blocked_killswitch` / `blocked_budget` ledger row before raising.
    """
    ctx = current_context()
    user_id = user_id or ctx.get("user_id")
    session_id = session_id or ctx.get("session_id")
    ip_hash = ip_hash or ctx.get("ip_hash")

    budget_cents, kill_switch = await _guard_settings()
    if kill_switch:
        await _record(
            feature=feature, model=model, call_site=call_site, input_tokens=0, output_tokens=0,
            cost_cents=0, status="blocked_killswitch", user_id=user_id, session_id=session_id, ip_hash=ip_hash,
        )
        raise LLMBudgetExceeded("kill_switch")

    est = max(int(estimate_cents or 0), 0) if billed else 0
    # Atomic reserve-then-check: INCRBY is atomic (Redis natively; the in-memory backend within the
    # single asyncio thread). A non-billed call adds 0, so it still trips only when already over budget.
    new_total = await counters.incrby(_day_key(), est, ttl_seconds=_DAY_TTL_SECONDS)
    if new_total > budget_cents:
        if est:
            await counters.incrby(_day_key(), -est, ttl_seconds=_DAY_TTL_SECONDS)  # roll the reservation back
        await _record(
            feature=feature, model=model, call_site=call_site, input_tokens=0, output_tokens=0,
            cost_cents=0, status="blocked_budget", user_id=user_id, session_id=session_id, ip_hash=ip_hash,
        )
        raise LLMBudgetExceeded("daily_budget")

    return Reservation(
        feature=feature, model=model, call_site=call_site, billed=billed, reserved_cents=est,
        user_id=user_id, session_id=session_id, ip_hash=ip_hash,
    )


async def settle(
    reservation: Reservation,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
    actual_cents: int = 0,
    status: str = "ok",
) -> None:
    """Reconcile the day counter to the actual cost (billed only) and write the ledger row."""
    actual = max(int(actual_cents or 0), 0) if reservation.billed else 0
    if reservation.billed:
        delta = actual - reservation.reserved_cents
        if delta:
            await counters.incrby(_day_key(), delta, ttl_seconds=_DAY_TTL_SECONDS)
    await _record(
        feature=reservation.feature, model=reservation.model, call_site=reservation.call_site,
        input_tokens=input_tokens, output_tokens=output_tokens, cost_cents=actual, status=status,
        user_id=reservation.user_id, session_id=reservation.session_id, ip_hash=reservation.ip_hash,
    )


async def spent_today() -> int:
    """Current day spend in euro cents (for the operator/analytics + smokes)."""
    return await counters.get(_day_key())


def reset_guard_cache() -> None:
    """Drop the cached guard settings (smoke scripts call this so a provider swap takes effect at once)."""
    global _guard_cache
    _guard_cache = None
