"""Deterministic, offline doubles for the cost guard: a fake Claude transport + a budget environment.

The LLM is non-deterministic, so these tests never assert generated text. Instead they control the
boundary BELOW `guarded_call`: a `FakeClaudeBackend` (injected via `claude_client.set_claude_backend`)
returns a fixed completion or raises/stalls on demand, and a `BudgetEnv` installs an in-memory counter
+ a controllable guard (budget ceiling / kill-switch) + an in-memory `llm_usage` sink (via the
`llm_budget` seams). No Anthropic call, no Redis, no DB row is touched, so the budget machinery itself
(reserve / settle / reconcile / block) is proven with zero spend.
"""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Awaitable, Callable

from app.core import counters, llm_budget
from app.core.claude_client import ClaudeCompletion
from app.core.counters import _InMemoryCounters

_DEFAULT_USAGE = {"input_tokens": 100, "output_tokens": 200, "total_tokens": 300}


class FakeClaudeBackend:
    """A `complete`/`stream_text` transport with a controllable `mode` (api == billed). Records every call
    so a test can prove the backend was NEVER reached when the guard blocked first."""

    def __init__(
        self,
        *,
        mode: str = "api",
        text: str = "a calm fixed answer",
        usage: dict[str, int] | None = None,
        raise_exc: BaseException | None = None,
        sleep: float = 0.0,
        deltas: list[str] | None = None,
    ) -> None:
        self.mode = mode
        self.text = text
        self.usage = dict(usage) if usage is not None else dict(_DEFAULT_USAGE)
        self.raise_exc = raise_exc
        self.sleep = sleep
        self.deltas = deltas if deltas is not None else ["a calm ", "fixed ", "answer"]
        self.calls: list[dict[str, Any]] = []
        self.stream_calls: list[dict[str, Any]] = []

    async def complete(
        self,
        *,
        system: Any,
        user_text: str,
        max_tokens: int,
        model: str | None = None,
        image_b64: str | None = None,
        image_media_type: str = "image/png",
        content_blocks: list[dict[str, Any]] | None = None,
        temperature: float | None = None,
    ) -> ClaudeCompletion:
        self.calls.append(
            {"system": system, "user_text": user_text, "max_tokens": max_tokens, "model": model,
             "content_blocks": content_blocks, "temperature": temperature}
        )
        if self.sleep:
            await asyncio.sleep(self.sleep)
        if self.raise_exc is not None:
            raise self.raise_exc
        return ClaudeCompletion(text=self.text, usage=dict(self.usage))

    async def stream_text(
        self,
        *,
        system: Any,
        messages: list[dict[str, Any]],
        max_tokens: int,
        model: str | None = None,
        temperature: float | None = None,
        on_complete: Callable[[ClaudeCompletion], Awaitable[None]] | None = None,
    ) -> AsyncIterator[str]:
        self.stream_calls.append({"messages": messages, "max_tokens": max_tokens, "model": model})
        for delta in self.deltas:
            if self.sleep:
                await asyncio.sleep(self.sleep)
            if self.raise_exc is not None:
                raise self.raise_exc
            yield delta
        if on_complete is not None:
            await on_complete(ClaudeCompletion(text="".join(self.deltas), usage=dict(self.usage)))


class BudgetEnv:
    """Installs the cost-guard seams: a fresh in-memory day counter, a controllable (budget, kill) guard,
    and an in-memory `llm_usage` sink. `rows` captures every ledger row written. Restore originals via
    `restore()` (the fixture does this on teardown)."""

    def __init__(self, *, budget_cents: int = 1_000_000, kill: bool = False) -> None:
        self.budget_cents = budget_cents
        self.kill = kill
        self.rows: list[dict[str, Any]] = []
        self._orig_counter: Any = None
        self._orig_provider: Any = None
        self._orig_sink: Any = None

    async def _provider(self) -> tuple[int, bool]:
        return self.budget_cents, self.kill

    async def _sink(self, row: dict[str, Any]) -> None:
        self.rows.append(row)

    def install(self) -> "BudgetEnv":
        self._orig_counter = counters._backend
        self._orig_provider = llm_budget._guard_provider
        self._orig_sink = llm_budget._usage_sink
        counters.set_counters_backend(_InMemoryCounters())
        llm_budget.set_guard_provider(self._provider)
        llm_budget.set_usage_sink(self._sink)
        llm_budget.reset_guard_cache()
        return self

    def set(self, *, budget_cents: int | None = None, kill: bool | None = None) -> None:
        """Change the live guard and drop the short cache so the change applies on the next call."""
        if budget_cents is not None:
            self.budget_cents = budget_cents
        if kill is not None:
            self.kill = kill
        llm_budget.reset_guard_cache()

    def restore(self) -> None:
        counters.set_counters_backend(self._orig_counter)
        llm_budget.set_guard_provider(self._orig_provider)
        llm_budget.set_usage_sink(self._orig_sink)
        llm_budget.reset_guard_cache()

    async def spent_today(self) -> int:
        return await llm_budget.spent_today()

    def rows_with(self, status: str) -> list[dict[str, Any]]:
        return [r for r in self.rows if r.get("status") == status]
