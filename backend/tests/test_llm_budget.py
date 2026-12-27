"""The cost wall: the daily LLM-spend guard + the kill-switch + the append-only usage ledger.

These prove the budget machinery itself (reserve / settle / reconcile / atomic rollback / kill-switch /
ceiling) with an in-memory counter and an in-memory ledger sink. No Anthropic call, no Redis, no DB: the
`billed` paths move the counter, the non-billed (subscription/fake) paths never do, and the kill-switch +
ceiling are mode-blind. The atomic reserve-then-rollback is what stops concurrent calls racing past budget.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest

from app.core import llm_budget
from app.core.counters import _InMemoryCounters
from app.core.llm_budget import LLMBudgetExceeded
from app.core.request_context import use_request_context


class TestInMemoryCounters:
    async def test_incrby_accumulates_and_returns_new_value(self):
        c = _InMemoryCounters()
        assert await c.incrby("k", 5, 60) == 5
        assert await c.incrby("k", 3, 60) == 8
        assert await c.get("k") == 8

    async def test_never_reads_or_writes_below_zero(self):
        c = _InMemoryCounters()
        await c.incrby("k", 10, 60)
        assert await c.incrby("k", -50, 60) == 0  # clamped, not negative
        assert await c.get("missing") == 0

    async def test_reset_clears_store(self):
        c = _InMemoryCounters()
        await c.incrby("k", 7, 60)
        c.reset()
        assert await c.get("k") == 0


class TestReserveSettle:
    async def test_billed_reserve_then_settle_reconciles_down(self, budget_env):
        budget_env.set(budget_cents=10_000)
        res = await llm_budget.reserve(feature="diag", model="claude-haiku-4-5", billed=True, estimate_cents=100)
        assert await budget_env.spent_today() == 100
        await llm_budget.settle(res, input_tokens=10, output_tokens=20, actual_cents=40, status="ok")
        assert await budget_env.spent_today() == 40  # reconciled down to the real cost
        ok = budget_env.rows_with("ok")
        assert len(ok) == 1 and ok[0]["cost_cents"] == 40
        assert ok[0]["input_tokens"] == 10 and ok[0]["output_tokens"] == 20

    async def test_settle_reconciles_up_when_actual_exceeds_estimate(self, budget_env):
        budget_env.set(budget_cents=10_000)
        res = await llm_budget.reserve(feature="agr", model="claude-sonnet-4-6", billed=True, estimate_cents=50)
        await llm_budget.settle(res, actual_cents=120, status="ok")
        assert await budget_env.spent_today() == 120
        ok = budget_env.rows_with("ok")
        assert len(ok) == 1 and ok[0]["cost_cents"] == 120  # the ledger row, not only the counter

    async def test_settle_equal_to_reservation_leaves_counter_unchanged(self, budget_env):
        budget_env.set(budget_cents=10_000)
        res = await llm_budget.reserve(feature="a", model="m", billed=True, estimate_cents=50)
        await llm_budget.settle(res, actual_cents=50, status="ok")
        assert await budget_env.spent_today() == 50  # delta is 0

    async def test_billed_call_with_zero_actual_cost_releases_to_zero(self, budget_env):
        budget_env.set(budget_cents=10_000)
        res = await llm_budget.reserve(feature="a", model="m", billed=True, estimate_cents=100)
        await llm_budget.settle(res, actual_cents=0, status="ok")  # the model returned nothing billable
        assert await budget_env.spent_today() == 0  # rolled back to zero, never negative

    async def test_non_billed_call_never_moves_the_counter(self, budget_env):
        res = await llm_budget.reserve(feature="diag", model="m", billed=False, estimate_cents=100)
        assert await budget_env.spent_today() == 0  # subscription/fake transport: €0
        await llm_budget.settle(res, actual_cents=100, status="ok")
        assert await budget_env.spent_today() == 0
        assert budget_env.rows_with("ok")[0]["cost_cents"] == 0

    async def test_error_settle_releases_the_reservation(self, budget_env):
        budget_env.set(budget_cents=10_000)
        res = await llm_budget.reserve(feature="agr", model="m", billed=True, estimate_cents=100)
        await llm_budget.settle(res, actual_cents=0, status="error")
        assert await budget_env.spent_today() == 0  # reservation rolled back
        error = budget_env.rows_with("error")
        assert len(error) == 1 and error[0]["cost_cents"] == 0  # a failure is charged nothing


class TestKillSwitch:
    async def test_kill_switch_blocks_billed_call_and_records(self, budget_env):
        budget_env.set(kill=True)
        with pytest.raises(LLMBudgetExceeded) as exc:
            await llm_budget.reserve(feature="diag", model="m", billed=True, estimate_cents=100)
        assert str(exc.value) == "kill_switch"
        assert await budget_env.spent_today() == 0
        assert len(budget_env.rows_with("blocked_killswitch")) == 1

    async def test_kill_switch_is_mode_blind(self, budget_env):
        budget_env.set(kill=True)
        with pytest.raises(LLMBudgetExceeded):
            await llm_budget.reserve(feature="diag", model="m", billed=False, estimate_cents=0)
        assert len(budget_env.rows_with("blocked_killswitch")) == 1


class TestDailyCeiling:
    async def test_ceiling_blocks_and_rolls_back_atomically(self, budget_env):
        budget_env.set(budget_cents=100)
        first = await llm_budget.reserve(feature="a", model="m", billed=True, estimate_cents=80)
        assert await budget_env.spent_today() == 80
        with pytest.raises(LLMBudgetExceeded) as exc:
            await llm_budget.reserve(feature="b", model="m", billed=True, estimate_cents=50)  # 80+50 > 100
        assert str(exc.value) == "daily_budget"
        assert await budget_env.spent_today() == 80  # rolled back, no leak from the denied reservation
        assert len(budget_env.rows_with("blocked_budget")) == 1
        # the first reservation is unaffected and still settles normally
        await llm_budget.settle(first, actual_cents=80, status="ok")
        assert await budget_env.spent_today() == 80

    async def test_exact_boundary_is_allowed(self, budget_env):
        budget_env.set(budget_cents=100)
        await llm_budget.reserve(feature="a", model="m", billed=True, estimate_cents=100)
        assert await budget_env.spent_today() == 100  # equal to the ceiling is allowed; only strictly over blocks

    async def test_non_billed_call_still_trips_when_already_over_budget(self, budget_env):
        budget_env.set(budget_cents=100)
        await llm_budget.reserve(feature="a", model="m", billed=True, estimate_cents=100)
        # a free call adds 0, but the mode-blind ceiling denies once the day is already at/over the limit
        # only when strictly over: push 1 cent over first
        await llm_budget.settle(
            (await llm_budget.reserve(feature="b", model="m", billed=True, estimate_cents=0)),
            actual_cents=0, status="ok",
        )
        # bump the counter strictly over the ceiling via a reconcile-up, then a free call must be denied
        res = await llm_budget.reserve(feature="c", model="m", billed=True, estimate_cents=0)
        await llm_budget.settle(res, actual_cents=5, status="ok")  # day now 105 > 100
        with pytest.raises(LLMBudgetExceeded):
            await llm_budget.reserve(feature="d", model="m", billed=False, estimate_cents=0)
        assert len(budget_env.rows_with("blocked_budget")) == 1  # the denial still writes its ledger row


class TestConcurrency:
    async def test_concurrent_reserves_cannot_race_past_the_ceiling(self, budget_env):
        """The atomic reserve-then-check is what stops N concurrent callers all reading an under-budget
        value and all proceeding. With a 100c ceiling and 50c each, exactly two may win, no matter how many
        race."""
        budget_env.set(budget_cents=100)

        async def one() -> bool:
            try:
                await llm_budget.reserve(feature="x", model="m", billed=True, estimate_cents=50)
                return True
            except LLMBudgetExceeded:
                return False

        outcomes = await asyncio.gather(*[one() for _ in range(10)])
        assert sum(outcomes) == 2  # exactly 100 / 50; the rest are rolled back and denied
        assert await budget_env.spent_today() == 100  # no leak past the ceiling


class TestLedgerCorrelation:
    async def test_reserve_pulls_correlation_from_request_context(self, budget_env):
        budget_env.set(budget_cents=10_000)
        uid = uuid.uuid4()
        with use_request_context(ip_hash="deadbeef", user_id=uid):
            res = await llm_budget.reserve(feature="diag", model="m", billed=True, estimate_cents=10)
            await llm_budget.settle(res, actual_cents=10, status="ok")
        row = budget_env.rows_with("ok")[0]
        assert row["ip_hash"] == "deadbeef" and row["user_id"] == uid

    def test_hash_ip_is_stable_one_way_and_none_safe(self):
        assert llm_budget.hash_ip(None) is None
        h = llm_budget.hash_ip("203.0.113.7")
        assert len(h) == 64 and h == llm_budget.hash_ip("203.0.113.7")
        assert h != llm_budget.hash_ip("203.0.113.8")
