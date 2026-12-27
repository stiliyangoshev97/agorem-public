"""The single guarded entry point every Claude call goes through: token cap + timeout + budget guard.

A `FakeClaudeBackend` stands in for the transport (the LLM is non-deterministic, so no generated text is
ever asserted). The load-bearing properties: the kill-switch and the daily ceiling deny a call BEFORE the
backend is reached (no spend leaks), a failure or timeout releases the reservation and records an `error`
row, a non-billed transport accrues €0, and the per-call token cap reaches the backend. `guarded_stream`
settles exactly once in its `finally`, even when the consumer stops early.
"""

from __future__ import annotations

import asyncio

import pytest

from app.config import get_settings
from app.core.claude_client import (
    LLMBudgetExceeded,
    _actual_cents,
    _block_reserve_tokens,
    _rates,
    _reserve_cents,
    guarded_call,
    guarded_stream,
)

_BIG_USAGE = {"input_tokens": 100_000, "output_tokens": 100_000, "total_tokens": 200_000}


class TestGuardedCall:
    async def test_happy_billed_call_returns_and_reconciles(self, budget_env, fake_claude):
        budget_env.set(budget_cents=1_000_000)
        fake = fake_claude(mode="api", text="a calm answer", usage=_BIG_USAGE)
        result = await guarded_call(system="sys", user_text="hi", feature="diag")
        assert result.text == "a calm answer"
        assert len(fake.calls) == 1
        ok = budget_env.rows_with("ok")
        assert len(ok) == 1 and ok[0]["status"] == "ok"
        assert ok[0]["input_tokens"] == 100_000 and ok[0]["output_tokens"] == 100_000
        # reconciled from the ~4c reservation to the EXACT rate-card cost, not merely "positive"
        expected = _actual_cents(get_settings().content_model, _BIG_USAGE)
        assert ok[0]["cost_cents"] == expected > 0
        assert await budget_env.spent_today() == expected

    async def test_kill_switch_blocks_before_backend(self, budget_env, fake_claude):
        budget_env.set(kill=True)
        fake = fake_claude(mode="api")
        with pytest.raises(LLMBudgetExceeded):
            await guarded_call(system="sys", user_text="hi", feature="diag")
        assert fake.calls == []  # the backend was NEVER reached
        assert len(budget_env.rows_with("blocked_killswitch")) == 1
        assert await budget_env.spent_today() == 0

    async def test_budget_ceiling_blocks_before_backend(self, budget_env, fake_claude):
        budget_env.set(budget_cents=0)  # any billed estimate is strictly over zero
        fake = fake_claude(mode="api")
        with pytest.raises(LLMBudgetExceeded):
            await guarded_call(system="sys", user_text="hi", feature="diag")
        assert fake.calls == []
        assert len(budget_env.rows_with("blocked_budget")) == 1
        assert await budget_env.spent_today() == 0

    async def test_backend_error_releases_reservation_and_records_error(self, budget_env, fake_claude):
        budget_env.set(budget_cents=1_000_000)
        fake = fake_claude(mode="api", raise_exc=ValueError("boom"))
        with pytest.raises(ValueError):
            await guarded_call(system="sys", user_text="hi", feature="diag")
        assert len(fake.calls) == 1  # backend reached, then failed
        assert len(budget_env.rows_with("error")) == 1
        assert await budget_env.spent_today() == 0  # reservation rolled back

    async def test_timeout_releases_reservation_and_records_error(self, budget_env, fake_claude):
        budget_env.set(budget_cents=1_000_000)
        fake_claude(mode="api", sleep=0.3)
        with pytest.raises(asyncio.TimeoutError):
            await guarded_call(system="sys", user_text="hi", feature="diag", timeout=0.02)
        assert len(budget_env.rows_with("error")) == 1
        assert await budget_env.spent_today() == 0

    async def test_non_billed_transport_accrues_zero(self, budget_env, fake_claude):
        budget_env.set(budget_cents=1_000_000)
        fake = fake_claude(mode="subscription", text="dev answer", usage=_BIG_USAGE)
        result = await guarded_call(system="sys", user_text="hi", feature="diag")
        assert result.text == "dev answer" and len(fake.calls) == 1
        assert await budget_env.spent_today() == 0  # subscription/fake transport never moves the counter
        assert budget_env.rows_with("ok")[0]["cost_cents"] == 0

    async def test_token_cap_reaches_backend(self, budget_env, fake_claude):
        budget_env.set(budget_cents=1_000_000)
        fake = fake_claude(mode="api")
        await guarded_call(system="s", user_text="u", max_tokens=123, feature="t")
        assert fake.calls[-1]["max_tokens"] == 123
        await guarded_call(system="s", user_text="u", feature="t")  # default cap from settings
        assert fake.calls[-1]["max_tokens"] == get_settings().llm_max_output_tokens


class TestGuardedStream:
    async def test_yields_deltas_and_settles_once(self, budget_env, fake_claude):
        budget_env.set(budget_cents=1_000_000)
        fake = fake_claude(mode="api", deltas=["a", "b", "c"], usage=_BIG_USAGE)
        collected = [
            d
            async for d in guarded_stream(
                system="s", messages=[{"role": "user", "content": "hi"}], feature="t"
            )
        ]
        assert "".join(collected) == "abc"
        assert len(fake.stream_calls) == 1
        assert len(budget_env.rows_with("ok")) == 1
        assert await budget_env.spent_today() == budget_env.rows_with("ok")[0]["cost_cents"] > 0

    async def test_settles_in_finally_on_early_close_with_char_fallback(self, budget_env, fake_claude):
        budget_env.set(budget_cents=1_000_000)
        fake_claude(mode="api", deltas=["abcd", "efgh", "ijkl"])
        agen = guarded_stream(system="s", messages=[{"role": "user", "content": "hi"}], feature="t")
        first = await agen.__anext__()
        await agen.aclose()  # consumer stops early; the finally must still settle
        assert first == "abcd"
        ok = budget_env.rows_with("ok")
        assert len(ok) == 1  # settled exactly once despite the early exit
        # on_complete never fired (stream cut off), so output tokens fall back to chars // _CHARS_PER_TOKEN
        assert ok[0]["output_tokens"] == len("abcd") // 4  # 4 chars / 4 = 1 token

    async def test_delta_timeout_does_not_hang_and_still_settles(self, budget_env, fake_claude):
        budget_env.set(budget_cents=1_000_000)
        fake_claude(mode="api", deltas=["a", "b"], sleep=0.3)  # slower than the per-token cap
        with pytest.raises(asyncio.TimeoutError):
            async for _ in guarded_stream(
                system="s", messages=[{"role": "user", "content": "hi"}], feature="t", delta_timeout=0.02
            ):
                pass
        assert len(budget_env.rows_with("ok")) == 1  # the finally settled the (zero-output) stream once


class TestRateCard:
    def test_rates_by_family_with_opus_fallback(self):
        assert _rates("claude-opus-4-8") == (1.5, 7.5)
        assert _rates("claude-sonnet-4-6") == (0.3, 1.5)
        assert _rates("claude-haiku-4-5") == (0.1, 0.5)
        assert _rates("some-unknown-model") == (1.5, 7.5)  # unknown costed at the priciest, never under
        assert _rates(None) == (1.5, 7.5)

    def test_actual_cents_applies_the_rate_card(self):
        # sonnet: 100k in * 0.3/1k + 100k out * 1.5/1k = 30 + 150 = 180
        assert _actual_cents("claude-sonnet-4-6", {"input_tokens": 100_000, "output_tokens": 100_000}) == 180
        # haiku, output only: 100k * 0.5/1k = 50
        assert _actual_cents("claude-haiku-4-5", {"input_tokens": 0, "output_tokens": 100_000}) == 50
        assert _actual_cents("m", {}) == 0

    def test_reserve_cents_rounds_up_and_never_under_reserves(self):
        # haiku, ~1000 input tokens (4000 chars) + 1000 output: 1000*0.1/1k + 1000*0.5/1k = 0.6 -> ceil 1
        assert _reserve_cents("claude-haiku-4-5", max_tokens=1000, input_chars=4000) == 1
        # a tiny cost still rounds UP to a whole cent (the reservation must never floor to 0)
        assert _reserve_cents("claude-haiku-4-5", max_tokens=100, input_chars=0) == 1


class TestBlockReservation:
    def test_none_and_empty_reserve_zero(self):
        assert _block_reserve_tokens(None) == 0
        assert _block_reserve_tokens([]) == 0

    def test_document_and_image_block_allowances_sum(self):
        assert _block_reserve_tokens([{"type": "document"}]) == 20_000
        assert _block_reserve_tokens([{"type": "image"}]) == 2_000
        # two images + one document: 2*2000 + 20000 = 24000 (a PDF is costed well above an image)
        assert _block_reserve_tokens([{"type": "image"}, {"type": "image"}, {"type": "document"}]) == 24_000
