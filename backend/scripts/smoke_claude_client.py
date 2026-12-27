"""Smoke test for the dual-mode Claude client (api vs subscription) + budget guard. Offline + free.

Run from backend/: .venv/bin/python -m scripts.smoke_claude_client
No real API or subscription calls — a FakeBackend is injected; mode-selection checks only construct
clients (no network). PASS/FAIL, exits 1 on failure.
"""

from __future__ import annotations

import asyncio
import os
import sys

from app.config import get_settings
from app.core import counters, llm_budget
from app.core.claude_client import (
    ClaudeCompletion,
    LLMBudgetExceeded,
    get_claude_backend,
    guarded_call,
    guarded_stream,
    reset_claude_client,
    set_claude_backend,
)

_failures: list[str] = []

# Offline budget seam: a fixed guard (no DB) + an in-memory llm_usage sink (no DB), in-memory counters.
_usage_rows: list[dict] = []


async def _fixed_guard() -> tuple[int, bool]:
    return get_settings().llm_daily_budget_cents, False


async def _fake_sink(row: dict) -> None:
    _usage_rows.append(row)


def _install_offline_budget() -> None:
    llm_budget.set_guard_provider(_fixed_guard)
    llm_budget.set_usage_sink(_fake_sink)
    llm_budget.reset_guard_cache()
    counters.reset_counters()
    _usage_rows.clear()


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}{f' — {detail}' if detail and not condition else ''}")
    if not condition:
        _failures.append(name)


class FakeBackend:
    """Records what guarded_call passed it; returns canned text. mode controls budget accrual."""

    def __init__(self, mode: str = "fake", output_tokens: int = 10, stream_chunks=("Hel", "lo")) -> None:
        self.mode = mode
        self._out = output_tokens
        self._chunks = stream_chunks
        self.last_max_tokens: int | None = None
        self.last_model: str | None = None

    async def complete(self, *, system, user_text, max_tokens, model=None, image_b64=None, image_media_type="image/png"):
        self.last_max_tokens = max_tokens
        self.last_model = model
        return ClaudeCompletion(text=f"echo:{user_text}", usage={"input_tokens": 5, "output_tokens": self._out, "total_tokens": 5 + self._out})

    async def stream_text(self, *, system, messages, max_tokens, model=None, temperature=None, on_complete=None):
        for chunk in self._chunks:
            yield chunk
        if on_complete is not None:
            text = "".join(self._chunks)
            await on_complete(ClaudeCompletion(text=text, usage={"input_tokens": 2, "output_tokens": len(text), "total_tokens": 2 + len(text)}))


async def run() -> None:
    settings = get_settings()
    _install_offline_budget()

    # 1. guarded_call routes through the injected backend; default max_tokens = the per-call cap.
    counters.reset_counters()
    fake = FakeBackend()
    set_claude_backend(fake)
    result = await guarded_call(system="you are calm", user_text="hi", feature="diagnostic", call_site="writer")
    check("guarded_call returns backend text", result.text == "echo:hi", result.text)
    check("guarded_call applies default token cap", fake.last_max_tokens == settings.llm_max_output_tokens, str(fake.last_max_tokens))

    # 1b. A successful call writes one 'ok' llm_usage row carrying feature + call_site.
    ok_rows = [r for r in _usage_rows if r["status"] == "ok"]
    check("guarded_call writes an ok llm_usage row", len(ok_rows) == 1, str(_usage_rows))
    check("llm_usage row carries feature + call_site", ok_rows and ok_rows[0]["feature"] == "diagnostic" and ok_rows[0]["call_site"] == "writer")

    # 2. Non-api backends accrue €0 (subscription/fake never trip the budget).
    check("fake mode accrues no euro spend", (await llm_budget.spent_today()) == 0, str(await llm_budget.spent_today()))

    # 3. Budget pre-check trips before spending when today's ceiling is already reached + writes a blocked row.
    _usage_rows.clear()
    await counters.incrby(llm_budget._day_key(), settings.llm_daily_budget_cents + 1, ttl_seconds=60)
    tripped = False
    try:
        await guarded_call(system="s", user_text="u", feature="diagnostic")
    except LLMBudgetExceeded:
        tripped = True
    check("budget kill-switch trips when over ceiling", tripped)
    check("over-budget call writes a blocked_budget row", any(r["status"] == "blocked_budget" for r in _usage_rows))
    counters.reset_counters()

    # 3b. The kill-switch denies every transport (mode-blind) + writes a blocked_killswitch row.
    _usage_rows.clear()
    async def _kill_on() -> tuple[int, bool]:
        return settings.llm_daily_budget_cents, True
    llm_budget.set_guard_provider(_kill_on)
    llm_budget.reset_guard_cache()
    set_claude_backend(FakeBackend(mode="fake"))
    killed = False
    try:
        await guarded_call(system="s", user_text="u", feature="diagnostic")
    except LLMBudgetExceeded:
        killed = True
    check("kill-switch denies a non-billed (fake) call too", killed)
    check("kill-switch writes a blocked_killswitch row", any(r["status"] == "blocked_killswitch" for r in _usage_rows))
    llm_budget.set_guard_provider(_fixed_guard)
    llm_budget.reset_guard_cache()
    counters.reset_counters()

    # 4. api-mode backend DOES accrue estimated euro spend (reserve then reconcile to actuals).
    # 100k output tokens at Sonnet's 1.5 cents/1K output (input ~0) = 150 cents (per-model input+output rate).
    set_claude_backend(FakeBackend(mode="api", output_tokens=100_000))
    await guarded_call(system="s", user_text="u", feature="diagnostic")
    check("api mode records estimated spend", (await llm_budget.spent_today()) == 150, str(await llm_budget.spent_today()))
    counters.reset_counters()

    # 5. guarded_stream yields deltas and records spend on completion.
    set_claude_backend(FakeBackend(mode="fake"))
    chunks = [c async for c in guarded_stream(system="s", messages=[{"role": "user", "content": "hi"}])]
    check("guarded_stream yields deltas", "".join(chunks) == "Hello", "".join(chunks))

    # 5b. An abandoned api-mode stream still records (estimated) spend — can't slip past the budget.
    counters.reset_counters()
    set_claude_backend(FakeBackend(mode="api", stream_chunks=("x" * 2000,)))
    agen = guarded_stream(system="s", messages=[{"role": "user", "content": "hi"}])
    await agen.__anext__()  # consume one delta, then abandon
    await agen.aclose()
    check("abandoned api stream records estimated spend", (await llm_budget.spent_today()) > 0, str(await llm_budget.spent_today()))
    counters.reset_counters()

    reset_claude_client()

    # 6. Mode selection: api with a key → api backend (constructs only, no network).
    orig_mode = os.environ.get("CLAUDE_AUTH_MODE")
    orig_key = os.environ.get("ANTHROPIC_API_KEY")
    try:
        os.environ["CLAUDE_AUTH_MODE"] = "api"
        os.environ["ANTHROPIC_API_KEY"] = "sk-test-not-used"
        get_settings.cache_clear()
        reset_claude_client()
        check("api mode selects the API backend", get_claude_backend().mode == "api")

        # 7. api mode without a key raises (production-safe guard).
        os.environ["ANTHROPIC_API_KEY"] = ""
        get_settings.cache_clear()
        reset_claude_client()
        raised = False
        try:
            get_claude_backend()
        except RuntimeError as exc:
            raised = "ANTHROPIC_API_KEY" in str(exc)
        check("api mode without key raises RuntimeError", raised)

        # 8. subscription mode → subscription backend if the SDK is installed, else a clear RuntimeError.
        os.environ["CLAUDE_AUTH_MODE"] = "subscription"
        get_settings.cache_clear()
        reset_claude_client()
        ok = False
        try:
            ok = get_claude_backend().mode == "subscription"
        except RuntimeError as exc:
            ok = "claude-agent-sdk" in str(exc)
        check("subscription mode selects SDK backend (or asks to install it)", ok)
    finally:
        if orig_mode is None:
            os.environ.pop("CLAUDE_AUTH_MODE", None)
        else:
            os.environ["CLAUDE_AUTH_MODE"] = orig_mode
        if orig_key is None:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        else:
            os.environ["ANTHROPIC_API_KEY"] = orig_key
        get_settings.cache_clear()
        reset_claude_client()

    # 9. Production fails closed: subscription mode + keyless api are both rejected at config load.
    from pydantic import ValidationError

    from app.config import Settings

    strong_jwt = "x" * 40

    def _settings_raises(**kw) -> bool:
        try:
            Settings(_env_file=None, **kw)
            return False
        except ValidationError:
            return True

    check(
        "production rejects subscription mode",
        _settings_raises(environment="production", claude_auth_mode="subscription", anthropic_api_key="k", jwt_secret=strong_jwt),
    )
    check(
        "production api mode requires a key",
        _settings_raises(environment="production", claude_auth_mode="api", anthropic_api_key="", jwt_secret=strong_jwt),
    )
    check(
        "production api mode with a key is accepted",
        not _settings_raises(environment="production", claude_auth_mode="api", anthropic_api_key="sk-live", jwt_secret=strong_jwt),
    )
    from app.config import DEV_JWT_SECRET

    check(
        "production rejects the default JWT secret",
        _settings_raises(environment="production", claude_auth_mode="api", anthropic_api_key="sk-live", jwt_secret=DEV_JWT_SECRET),
    )
    check(
        "dev may run subscription without a key",
        not _settings_raises(environment="development", claude_auth_mode="subscription", anthropic_api_key="", jwt_secret=strong_jwt),
    )


def main() -> None:
    asyncio.run(run())
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {', '.join(_failures)}")
        sys.exit(1)
    print("ALL claude_client CHECKS PASSED")


if __name__ == "__main__":
    main()
