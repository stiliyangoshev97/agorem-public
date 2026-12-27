"""Smoke test for Feature 10 (Security & Abuse Protection). Offline, PASS/FAIL, exits 1.

Run from backend/ AFTER `alembic upgrade head`: .venv/bin/python -m scripts.smoke_security

Fully offline: fakes for Claude + the Turnstile siteverify HTTP call + (mostly) the llm_usage sink;
in-memory counters. The local DB is touched only for one end-to-end llm_usage write + read-back (proving
the migration + model + real writer work). No real Claude/Cloudflare calls, no emails. Asserts the NEW
security mechanisms this feature added; cross-feature BOLA 404 / the agreement sign 403 are covered
exhaustively by smoke_products / smoke_agreements / smoke_diagnostic. (The Info RAG chatbot + OpenAI
embeddings were removed; Agorem is Anthropic-only, so those checks are gone.)
"""

from __future__ import annotations

import asyncio
import sys
import uuid

import httpx
from pydantic import ValidationError

from app.config import get_settings
from app.core import counters, llm_budget
from app.core import turnstile as ts
from app.core.claude_client import ClaudeCompletion, LLMBudgetExceeded, guarded_call, reset_claude_client, set_claude_backend
from app.core.exceptions import ForbiddenException
from app.core.llm_budget import hash_ip
from app.core.rate_limit import limiter
from app.core.request_context import use_request_context
from app.core.sanitize import sanitize_text
from app.features.diagnostic.diagnostic_schemas import WishRequest
from app.db.session import async_session_factory
from app.main import app

_failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}{f' - {detail}' if detail and not condition else ''}")
    if not condition:
        _failures.append(name)


# ── fakes ──────────────────────────────────────────────────────────
class FakeClaude:
    mode = "api"  # billed, so the budget counter + cost are exercised

    async def complete(self, *, system, user_text, max_tokens, model=None, image_b64=None, image_media_type="image/png"):
        return ClaudeCompletion(text="A calm, on voice answer.", usage={"input_tokens": 20, "output_tokens": 1000, "total_tokens": 1020})

    async def stream_text(self, *, system, messages, max_tokens, model=None, on_complete=None):
        if on_complete:
            await on_complete(ClaudeCompletion(text="", usage={}))
        if False:
            yield ""  # pragma: no cover — makes this an async generator


# captured (in-memory) llm_usage sink + a fixed guard so most checks need no DB
_rows: list[dict] = []


async def _capture_sink(row: dict) -> None:
    _rows.append(dict(row))


async def _fixed_guard() -> tuple[int, bool]:
    return get_settings().llm_daily_budget_cents, False


# fake Turnstile siteverify (no network): controls the {success, action} the server sees
class _FakeResp:
    def __init__(self, data: dict) -> None:
        self._data = data

    def json(self) -> dict:
        return self._data


class _FakeHttpxClient:
    result: dict = {}
    raises: bool = False

    def __init__(self, *args, **kwargs) -> None:
        pass

    async def __aenter__(self) -> "_FakeHttpxClient":
        return self

    async def __aexit__(self, *args) -> bool:
        return False

    async def post(self, url, data=None):
        if _FakeHttpxClient.raises:
            raise httpx.HTTPError("simulated Cloudflare outage")
        return _FakeResp(_FakeHttpxClient.result)


class _FakeHttpxModule:
    AsyncClient = _FakeHttpxClient
    HTTPError = httpx.HTTPError


def _install_offline() -> None:
    llm_budget.set_guard_provider(_fixed_guard)
    llm_budget.set_usage_sink(_capture_sink)
    llm_budget.reset_guard_cache()
    counters.reset_counters()
    set_claude_backend(FakeClaude())
    _rows.clear()


async def run() -> None:
    settings = get_settings()
    limiter.enabled = False
    _install_offline()

    # ── 1. Text/HTML sanitisation (nh3 empty allowlist + control-char strip) ──
    cleaned = sanitize_text("<script>alert(1)</script>Hello <b>there</b>\x00 world")
    check("sanitize strips all HTML tags", "<" not in cleaned and "script" not in cleaned, cleaned)
    check("sanitize drops script content + keeps text", "Hello" in cleaned and "there" in cleaned and "alert" not in cleaned, cleaned)
    check("sanitize strips control chars", "\x00" not in cleaned, repr(cleaned))

    # ── 2. Input caps: extra='forbid' + per-field max_length (Pydantic boundary) ──
    # wish-box cap is exactly 1000 (SPEC §2a; was 2000)
    try:
        WishRequest(wish="x" * 1000)
        ok_1000 = True
    except ValidationError:
        ok_1000 = False
    over_1001 = False
    try:
        WishRequest(wish="x" * 1001)
    except ValidationError:
        over_1001 = True
    check("wish-box accepts 1000 chars", ok_1000)
    check("wish-box rejects 1001 chars (cap is 1000)", over_1001)

    over_extra = False
    try:
        WishRequest(wish="hi", evil="y")  # type: ignore[call-arg]
    except ValidationError:
        over_extra = True
    check("WishRequest rejects an extra field (extra=forbid)", over_extra)

    # ── 3. Turnstile verified server-side BEFORE any LLM/email work ──
    ts.httpx = _FakeHttpxModule  # type: ignore[assignment]
    try:
        # dev: no secret -> bypass (a bad/missing token still passes; backend has nothing to verify against)
        settings.turnstile_secret_key = ""
        bypassed = True
        try:
            await ts.verify_turnstile(None, action="login_request")
        except ForbiddenException:
            bypassed = False
        check("no secret key -> Turnstile bypassed (dev)", bypassed)

        settings.turnstile_secret_key = "test-secret"
        # success + matching action -> passes
        _FakeHttpxClient.result, _FakeHttpxClient.raises = {"success": True, "action": "login_request"}, False
        passed = True
        try:
            await ts.verify_turnstile("tok", action="login_request")
        except ForbiddenException:
            passed = False
        check("valid token + matching action passes", passed)

        # success: false -> 403
        _FakeHttpxClient.result = {"success": False, "error-codes": ["invalid-input-response"]}
        denied = False
        try:
            await ts.verify_turnstile("tok", action="login_request")
        except ForbiddenException:
            denied = True
        check("failed Turnstile -> ForbiddenException (403)", denied)

        # action binding: a token minted for another surface can't be replayed
        _FakeHttpxClient.result = {"success": True, "action": "diagnostic_start"}
        action_bound = False
        try:
            await ts.verify_turnstile("tok", action="login_request")
        except ForbiddenException:
            action_bound = True
        check("action mismatch -> ForbiddenException (replay across surfaces blocked)", action_bound)

        # outage -> fail closed
        _FakeHttpxClient.raises = True
        fail_closed = False
        try:
            await ts.verify_turnstile("tok", action="login_request")
        except ForbiddenException:
            fail_closed = True
        check("Turnstile outage -> fail closed (403)", fail_closed)
        _FakeHttpxClient.raises = False

        # End-to-end through the app: a failing token costs no LLM/email work (403 before business logic)
        # on the login-request email-send surface (Turnstile-before-email).
        _FakeHttpxClient.result = {"success": False}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            r = await client.post("/api/auth/login/request", json={"email": "x@example.com", "turnstile_token": "bad"})
            check("login code request: bad token -> 403 (before email)", r.status_code == 403, str(r.status_code))

            # A valid token passes Turnstile, then the login path continues (204, no enumeration) — proving
            # Turnstile ran first and the request continued to business logic.
            _FakeHttpxClient.result = {"success": True, "action": "login_request"}
            r = await client.post("/api/auth/login/request", json={"email": "sec-ok@example.com", "turnstile_token": "ok"})
            check("login code request: valid token -> past Turnstile (204)", r.status_code == 204, str(r.status_code))
    finally:
        settings.turnstile_secret_key = ""
        ts.httpx = httpx  # type: ignore[assignment]

    # ── 4. Budget kill-switch + the llm_usage ledger ──
    counters.reset_counters()
    _rows.clear()
    await guarded_call(system="s", user_text="u", feature="diagnostic", call_site="writer")
    ok_rows = [r for r in _rows if r["status"] == "ok"]
    check("a Claude call writes an ok llm_usage row", len(ok_rows) == 1 and ok_rows[0]["feature"] == "diagnostic", str(_rows))
    check("the ok row records call_site + a real cost (api mode)", ok_rows and ok_rows[0]["call_site"] == "writer" and ok_rows[0]["cost_cents"] > 0)

    _rows.clear()
    await counters.incrby(llm_budget._day_key(), settings.llm_daily_budget_cents + 1, ttl_seconds=60)
    tripped = False
    try:
        await guarded_call(system="s", user_text="u", feature="diagnostic")
    except LLMBudgetExceeded:
        tripped = True
    check("over-budget -> LLMBudgetExceeded (graceful deny)", tripped)
    check("over-budget writes a blocked_budget row", any(r["status"] == "blocked_budget" for r in _rows))
    counters.reset_counters()

    async def _kill_on() -> tuple[int, bool]:
        return settings.llm_daily_budget_cents, True

    llm_budget.set_guard_provider(_kill_on)
    llm_budget.reset_guard_cache()
    _rows.clear()
    killed = False
    try:
        await guarded_call(system="s", user_text="u", feature="diagnostic")
    except LLMBudgetExceeded:
        killed = True
    check("kill-switch on -> denies every call", killed)
    check("kill-switch writes a blocked_killswitch row", any(r["status"] == "blocked_killswitch" for r in _rows))
    llm_budget.set_guard_provider(_fixed_guard)
    llm_budget.reset_guard_cache()
    counters.reset_counters()

    # ── 4b. Atomic reserve: concurrent reservations can never race past the ceiling (review HIGH fix) ──
    async def _tiny_budget() -> tuple[int, bool]:
        return 10, False  # only two 5-cent reservations fit

    llm_budget.set_guard_provider(_tiny_budget)
    llm_budget.reset_guard_cache()
    counters.reset_counters()

    async def _try_reserve() -> bool:
        try:
            await llm_budget.reserve(feature="race", model="m", billed=True, estimate_cents=5)
            return True
        except LLMBudgetExceeded:
            return False

    granted = sum(await asyncio.gather(*[_try_reserve() for _ in range(20)]))
    spent = await llm_budget.spent_today()
    check("atomic reserve: 20 concurrent reservations never overspend", granted * 5 <= 10 and spent <= 10, f"granted={granted} spent={spent}")
    llm_budget.set_guard_provider(_fixed_guard)
    llm_budget.reset_guard_cache()
    counters.reset_counters()

    # ── 4c. ip_hash flows from the request context into the ledger, hashed (review MED fix) ──
    _rows.clear()
    with use_request_context(ip_hash=hash_ip("203.0.113.7")):
        await guarded_call(system="s", user_text="u", feature="diagnostic", call_site="answer")
    tagged = [r for r in _rows if r["status"] == "ok"]
    check("llm_usage ip_hash populated from request context", tagged and tagged[0]["ip_hash"] and len(tagged[0]["ip_hash"]) == 64)
    check("the stored IP is a one-way hash, never the raw address", tagged and "203.0.113.7" not in (tagged[0]["ip_hash"] or ""))
    counters.reset_counters()

    # ── 5. Ownership / no existence leak (representative; full BOLA in other smokes) ──
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # Identity-first (0.70.0): the answer route requires auth, so an unauthenticated call is refused
        # before any session lookup (401) — it cannot leak whether a session exists. Authed ownership 404s
        # are covered in smoke_diagnostic.
        r = await client.post(f"/api/diagnostic/{uuid.uuid4()}/answer", json={"answer": "hello"})
        check("unauthenticated diagnostic answer -> 401 (no leak)", r.status_code == 401, str(r.status_code))

    # ── 6. llm_usage end-to-end: the REAL DB sink persists a row (migration 0011 + model + writer) ──
    llm_budget.set_usage_sink(llm_budget._write_usage_to_db)
    llm_budget.set_guard_provider(llm_budget._load_guard_from_db)
    llm_budget.reset_guard_cache()
    counters.reset_counters()
    marker = f"smoke_security_{uuid.uuid4().hex}"
    reservation = await llm_budget.reserve(feature=marker, model="smoke", call_site="db_writeback", billed=False, estimate_cents=0)
    await llm_budget.settle(reservation, input_tokens=1, output_tokens=2, actual_cents=0, status="ok")
    async with async_session_factory() as session:
        from sqlalchemy import delete, select

        from app.db.models.llm_usage import LlmUsage

        row = (await session.execute(select(LlmUsage).where(LlmUsage.feature == marker))).scalar_one_or_none()
        check("the default sink persists a real llm_usage row to Postgres", row is not None and row.status == "ok")
        await session.execute(delete(LlmUsage).where(LlmUsage.feature == marker))  # keep the dev table tidy
        await session.commit()

    reset_claude_client()


def main() -> None:
    asyncio.run(run())
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {', '.join(_failures)}")
        sys.exit(1)
    print("ALL security CHECKS PASSED")


if __name__ == "__main__":
    main()
