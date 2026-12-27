"""Single entry point for Claude — abstracts API vs subscription auth, budget-guarded.

Two transport backends, picked at startup by `settings.claude_auth_mode`:
- `api`          (production): direct Anthropic HTTP API via `AsyncAnthropic`,
                 billed against `ANTHROPIC_API_KEY`.
- `subscription` (local dev only): routes through `claude-agent-sdk`, which wraps
                 the local `claude` CLI runtime — billed against the logged-in
                 Claude Pro/Max subscription, NOT the API. No API tokens wasted in
                 dev. Requires the `claude` CLI installed + authenticated
                 (`claude /login`) and `pip install claude-agent-sdk`.

Every call routes through `guarded_call` / `guarded_stream`, which enforce the
per-call token cap, a wall-clock timeout, and the global daily LLM-spend guard
(`core/llm_budget`: reserve-before-call, reconcile-after, against a Redis day
counter with an in-memory fallback). The euro budget + `llm_usage` ledger apply
to **api mode** (real billing); the subscription/fake transports accrue €0 and
never move the counter. Every call writes one `llm_usage` row (ok / error /
blocked_budget / blocked_killswitch); the kill-switch denies every transport.

System prompts accept `str` or `list[dict]` content blocks (API-native, with
optional `cache_control` for prompt caching). The subscription backend flattens
the list to a string and drops cache markers (caching is an API-only optimisation).
"""

from __future__ import annotations

import asyncio
import logging
import math
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

from anthropic import AsyncAnthropic

from app.config import get_settings
from app.core import llm_budget
from app.core.llm_budget import LLMBudgetExceeded  # re-exported: callers degrade this gracefully

__all__ = [
    "ClaudeCompletion",
    "LLMBudgetExceeded",
    "guarded_call",
    "guarded_stream",
    "get_claude_backend",
    "set_claude_backend",
    "reset_claude_client",
]

logger = logging.getLogger(__name__)

# Per-model rate card for the budget estimate: euro cents per 1K tokens, (input, output). USD per Mtok / 10
# = cents per 1K, treating $1 ~ EUR 1 (the conservative direction for a spend guard). Matched by family
# substring in the model id; an unrecognised model falls back to the priciest (Opus) so the budget never
# under-reserves. Update on a price change.
_MODEL_RATES: dict[str, tuple[float, float]] = {
    "opus": (1.5, 7.5),    # Opus 4.x: $15 in / $75 out per Mtok
    "sonnet": (0.3, 1.5),  # Sonnet 4.6: $3 in / $15 out per Mtok
    "haiku": (0.1, 0.5),   # Haiku 4.5: $1 in / $5 out per Mtok
}
_FALLBACK_RATE = _MODEL_RATES["opus"]  # an unknown model is costed at the priciest rate (never under-reserve)

# Streaming wall-clock cap (max wait between tokens) + a char→token fallback for cut-off streams with no usage.
_STREAM_DELTA_TIMEOUT = 60.0
_CHARS_PER_TOKEN = 4

# Image/document content blocks bill far more input than their JSON length implies (an image is priced by
# pixels, a PDF page as an image + its text). The text-length estimate alone would under-reserve the budget,
# so each attached block adds a generous flat input-token allowance to the pre-call reservation. Over-
# reserving is the SAFE direction for a spend guard (the post-call settle reconciles down to real usage); a
# standard-model image caps near 1,600 tokens and a multi-page PDF can run far higher, so a document block is
# costed well above a single image. These bound the RESERVATION only, never the actual bill.
_IMAGE_BLOCK_TOKENS = 2_000
_DOCUMENT_BLOCK_TOKENS = 20_000


@dataclass
class ClaudeCompletion:
    """Result of a single non-streaming call. Backend-agnostic shape."""

    text: str
    usage: dict[str, int] = field(default_factory=dict)  # input_tokens / output_tokens / total_tokens


def _rates(model: str | None) -> tuple[float, float]:
    """(input, output) euro cents per 1K tokens for the model, by family substring; Opus rate if unknown."""
    name = (model or "").lower()
    for family, rate in _MODEL_RATES.items():
        if family in name:
            return rate
    return _FALLBACK_RATE


def _actual_cents(model: str | None, usage: dict[str, int]) -> int:
    """Actual euro-cent cost of a completed call, from real input AND output tokens at the model's rate."""
    in_rate, out_rate = _rates(model)
    cost = usage.get("input_tokens", 0) / 1000 * in_rate + usage.get("output_tokens", 0) / 1000 * out_rate
    return round(cost)


def _reserve_cents(model: str | None, max_tokens: int, input_chars: int) -> int:
    """Estimated MAX euro cost reserved before a call: the estimated input (from the prompt length) plus the
    full output cap, at the model's rate, rounded UP so the reservation never under-shoots the real bill."""
    in_rate, out_rate = _rates(model)
    est_input_tokens = math.ceil(input_chars / _CHARS_PER_TOKEN)
    cost = est_input_tokens / 1000 * in_rate + max_tokens / 1000 * out_rate
    return math.ceil(cost)


# ── shared content helpers ──
def _build_user_content(
    user_text: str,
    image_b64: str | None,
    image_media_type: str,
    content_blocks: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]] | str:
    """The user-turn content. Plain text when there is nothing attached; otherwise the attached blocks
    (a pre-built image/document block, or the legacy single image) first, then the instruction text last,
    so the model reads the document/image as DATA and the instruction as the task."""
    blocks: list[dict[str, Any]] = list(content_blocks or [])
    if image_b64:
        blocks.append(
            {"type": "image", "source": {"type": "base64", "media_type": image_media_type, "data": image_b64}}
        )
    if not blocks:
        return user_text
    blocks.append({"type": "text", "text": user_text})
    return blocks


def _block_reserve_tokens(content_blocks: list[dict[str, Any]] | None) -> int:
    """A conservative input-token allowance for attached image/document blocks (never under-reserve)."""
    total = 0
    for block in content_blocks or []:
        kind = block.get("type") if isinstance(block, dict) else None
        total += _DOCUMENT_BLOCK_TOKENS if kind == "document" else _IMAGE_BLOCK_TOKENS
    return total


def _flatten_system_to_str(system: str | list[dict[str, Any]]) -> str:
    """Subscription backend can't carry cache markers — concatenate text blocks, drop cache_control."""
    if isinstance(system, str):
        return system
    parts = [b.get("text", "") for b in system if isinstance(b, dict) and b.get("type") == "text" and b.get("text")]
    return "\n\n".join(parts)


def _extract_text_delta(event: Any) -> str | None:
    """Best-effort text-delta extraction from a partial-message StreamEvent (shape varies across SDK versions)."""
    if event is None:
        return None
    delta = getattr(event, "delta", None)
    if delta is not None and getattr(delta, "type", None) == "text_delta" and getattr(delta, "text", None):
        return delta.text
    if isinstance(event, dict):
        d = event.get("delta") or {}
        if isinstance(d, dict) and d.get("type") == "text_delta" and d.get("text"):
            return d["text"]
    return None


def _usage_from(obj: Any) -> dict[str, int]:
    if obj is None:
        return {}
    get = obj.get if isinstance(obj, dict) else lambda k, d=0: getattr(obj, k, d) or d
    in_t = int(get("input_tokens", 0) or 0)
    out_t = int(get("output_tokens", 0) or 0)
    return {"input_tokens": in_t, "output_tokens": out_t, "total_tokens": in_t + out_t}


# ───────────────────────────────────────────────────────────────────
# Backend A — direct Anthropic HTTP API (production)
# ───────────────────────────────────────────────────────────────────
class _AnthropicAPIBackend:
    mode = "api"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.anthropic_api_key:
            raise RuntimeError("claude_auth_mode='api' requires ANTHROPIC_API_KEY in the environment")
        self._client = AsyncAnthropic(api_key=settings.anthropic_api_key)

    def _model(self, model: str | None) -> str:
        return model or get_settings().content_model

    async def complete(
        self,
        *,
        system: str | list[dict[str, Any]],
        user_text: str,
        max_tokens: int,
        model: str | None = None,
        temperature: float | None = None,
        image_b64: str | None = None,
        image_media_type: str = "image/png",
        content_blocks: list[dict[str, Any]] | None = None,
    ) -> ClaudeCompletion:
        content = _build_user_content(user_text, image_b64, image_media_type, content_blocks)
        response = await self._client.messages.create(
            model=self._model(model),
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            **({"temperature": temperature} if temperature is not None else {}),
        )
        text = "".join(
            getattr(b, "text", "") or "" for b in (response.content or []) if getattr(b, "type", None) == "text"
        )
        return ClaudeCompletion(text=text, usage=_usage_from(getattr(response, "usage", None)))

    async def stream_text(
        self,
        *,
        system: str | list[dict[str, Any]],
        messages: list[dict[str, Any]],
        max_tokens: int,
        model: str | None = None,
        temperature: float | None = None,
        on_complete: Callable[[ClaudeCompletion], Awaitable[None]] | None = None,
    ) -> AsyncIterator[str]:
        accumulated: list[str] = []
        async with self._client.messages.stream(
            model=self._model(model),
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            **({"temperature": temperature} if temperature is not None else {}),
        ) as stream:
            async for delta in stream.text_stream:
                accumulated.append(delta)
                yield delta
            final = await stream.get_final_message()
        if on_complete is not None:
            await on_complete(ClaudeCompletion(text="".join(accumulated), usage=_usage_from(getattr(final, "usage", None))))


# ───────────────────────────────────────────────────────────────────
# Backend B — claude-agent-sdk (Claude Pro/Max subscription, dev only)
# ───────────────────────────────────────────────────────────────────
# The bundled Claude Code CLI counts an image/PDF-attached turn so that `--max-turns 1` is exceeded
# (it errors "Reached maximum number of turns (1)") even though the call finishes in one turn; a
# text-only turn completes under 1. So a vision read (Invoices to Spreadsheet) needs the headroom in
# dev, while text stays tightly bounded. Dev transport only; production api mode is unaffected.
_VISION_MAX_TURNS = 4


class _SubscriptionSDKBackend:
    mode = "subscription"

    def __init__(self) -> None:
        try:
            from claude_agent_sdk import ClaudeAgentOptions, query
        except ImportError as exc:
            raise RuntimeError(
                "claude_auth_mode='subscription' requires `claude-agent-sdk`. "
                "Install it (`pip install claude-agent-sdk`) and ensure the `claude` CLI is "
                "installed + logged in (`claude /login`)."
            ) from exc
        self._query = query
        self._options = ClaudeAgentOptions

    def _model(self, model: str | None) -> str:
        return model or get_settings().content_model

    async def complete(
        self,
        *,
        system: str | list[dict[str, Any]],
        user_text: str,
        max_tokens: int,
        model: str | None = None,
        temperature: float | None = None,  # accepted for signature parity; the CLI runtime owns sampling
        image_b64: str | None = None,
        image_media_type: str = "image/png",
        content_blocks: list[dict[str, Any]] | None = None,
    ) -> ClaudeCompletion:
        from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock

        options = self._options(
            system_prompt=_flatten_system_to_str(system),
            model=self._model(model),
            allowed_tools=[],
            max_turns=_VISION_MAX_TURNS if (content_blocks or image_b64) else 1,
            permission_mode="bypassPermissions",
        )

        content = _build_user_content(user_text, image_b64, image_media_type, content_blocks)
        if isinstance(content, list):
            async def prompt_stream() -> AsyncIterator[dict[str, Any]]:
                yield {"type": "user", "message": {"role": "user", "content": content}}
            prompt_arg: Any = prompt_stream()
        else:
            prompt_arg = user_text

        text_parts: list[str] = []
        usage: dict[str, int] = {}
        async for message in self._query(prompt=prompt_arg, options=options):
            if isinstance(message, AssistantMessage):
                text_parts.extend(b.text or "" for b in message.content if isinstance(b, TextBlock))
            elif isinstance(message, ResultMessage):
                usage = _usage_from(getattr(message, "usage", None))
        return ClaudeCompletion(text="".join(text_parts), usage=usage)

    async def stream_text(
        self,
        *,
        system: str | list[dict[str, Any]],
        messages: list[dict[str, Any]],
        max_tokens: int,
        model: str | None = None,
        temperature: float | None = None,  # accepted for signature parity; the CLI runtime owns sampling
        on_complete: Callable[[ClaudeCompletion], Awaitable[None]] | None = None,
    ) -> AsyncIterator[str]:
        from claude_agent_sdk import AssistantMessage, ResultMessage, StreamEvent, TextBlock

        options = self._options(
            system_prompt=_flatten_system_to_str(system),
            model=self._model(model),
            allowed_tools=[],
            max_turns=1,
            permission_mode="bypassPermissions",
            include_partial_messages=True,
        )

        async def prompt_stream() -> AsyncIterator[dict[str, Any]]:
            history = [f"{m.get('role', 'user')}: {m.get('content', '')}" for m in messages[:-1]]
            last = messages[-1].get("content", "") if messages else ""
            body = "\n".join(history) + ("\n\n" if history else "") + str(last)
            yield {"type": "user", "message": {"role": "user", "content": body}}

        accumulated: list[str] = []
        yielded_delta = False
        usage: dict[str, int] = {}
        async for message in self._query(prompt=prompt_stream(), options=options):
            if isinstance(message, StreamEvent):
                delta = _extract_text_delta(getattr(message, "event", None) or getattr(message, "data", None)) or _extract_text_delta(message)
                if delta:
                    accumulated.append(delta)
                    yielded_delta = True
                    yield delta
            elif isinstance(message, AssistantMessage) and not yielded_delta:
                for block in message.content:
                    if isinstance(block, TextBlock) and block.text:
                        accumulated.append(block.text)
                        yield block.text
            elif isinstance(message, ResultMessage):
                usage = _usage_from(getattr(message, "usage", None))
        if on_complete is not None:
            await on_complete(ClaudeCompletion(text="".join(accumulated), usage=usage))


# ───────────────────────────────────────────────────────────────────
# Backend factory + injection seam (tests inject a fake here)
# ───────────────────────────────────────────────────────────────────
_backend: Any | None = None


def get_claude_backend() -> Any:
    """Return the per-process Claude transport backend, picked by `claude_auth_mode`.

    Exposes `complete(...)` / `stream_text(...)` and a `mode` attribute. Built lazily,
    so the app boots in `api` mode even without a key (only a real call would raise).
    """
    global _backend
    if _backend is not None:
        return _backend
    mode = get_settings().claude_auth_mode
    if mode == "subscription":
        logger.info("Claude client: subscription backend (claude-agent-sdk, local credits — no API spend)")
        _backend = _SubscriptionSDKBackend()
    else:
        logger.info("Claude client: API backend (AsyncAnthropic, billed against ANTHROPIC_API_KEY)")
        _backend = _AnthropicAPIBackend()
    return _backend


def set_claude_backend(backend: Any) -> None:
    """Override the backend (the pre-MVP smoke scripts inject a FakeClaudeBackend — offline + free)."""
    global _backend
    _backend = backend


def reset_claude_client() -> None:
    """Clear the singleton (used by tests to swap auth mode at runtime)."""
    global _backend
    _backend = None


# ───────────────────────────────────────────────────────────────────
# Guarded entry points — every Claude call in the app goes through these
# ───────────────────────────────────────────────────────────────────
def _resolve_model(model: str | None) -> str:
    return model or get_settings().content_model


async def guarded_call(
    *,
    system: str | list[dict[str, Any]],
    user_text: str,
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    image_b64: str | None = None,
    image_media_type: str = "image/png",
    content_blocks: list[dict[str, Any]] | None = None,
    timeout: float = 90.0,
    feature: str = "unknown",
    call_site: str | None = None,
) -> ClaudeCompletion:
    """Run one Claude completion behind the token cap + wall-clock timeout + daily budget guard.

    Reserves the estimated max cost before the call (api mode only), reconciles to actuals after, and
    writes one `llm_usage` row. Raises `LLMBudgetExceeded` (kill-switch on or ceiling reached) before
    spending anything; raises `asyncio.TimeoutError` if the call exceeds `timeout`. A failure records an
    `error` row and releases the reservation. Services degrade these gracefully.

    `temperature` (when set) is forwarded to the model; leave it None for the provider default. Pin it to
    0 where a reproducible result matters, as the contract_review evaluator does, so the same input yields
    the same output.

    `content_blocks` (when set) is a list of API-native content blocks (an image or a PDF document block)
    sent with the user turn alongside the instruction text, for the vision products (Invoices to
    Spreadsheet). Their input-token cost is added to the pre-call reservation so the budget never
    under-reserves; the fake/offline backend accepts and ignores them.
    """
    backend = get_claude_backend()
    settings = get_settings()
    cap = max_tokens or settings.llm_max_output_tokens
    billed = getattr(backend, "mode", None) == "api"
    resolved_model = _resolve_model(model)
    input_chars = len(_flatten_system_to_str(system)) + len(user_text)

    estimate_cents = _reserve_cents(resolved_model, cap, input_chars)
    block_tokens = _block_reserve_tokens(content_blocks)
    if block_tokens:
        in_rate, _ = _rates(resolved_model)
        estimate_cents += math.ceil(block_tokens / 1000 * in_rate)

    reservation = await llm_budget.reserve(
        feature=feature,
        model=resolved_model,
        call_site=call_site,
        billed=billed,
        estimate_cents=estimate_cents,
    )
    try:
        result = await asyncio.wait_for(
            backend.complete(
                system=system,
                user_text=user_text,
                max_tokens=cap,
                model=model,
                image_b64=image_b64,
                image_media_type=image_media_type,
                **({"content_blocks": content_blocks} if content_blocks else {}),
                **({"temperature": temperature} if temperature is not None else {}),
            ),
            timeout=timeout,
        )
    except BaseException:
        await llm_budget.settle(reservation, actual_cents=0, status="error")
        raise
    await llm_budget.settle(
        reservation,
        input_tokens=result.usage.get("input_tokens", 0),
        output_tokens=result.usage.get("output_tokens", 0),
        actual_cents=_actual_cents(resolved_model, result.usage),
        status="ok",
    )
    return result


async def guarded_stream(
    *,
    system: str | list[dict[str, Any]],
    messages: list[dict[str, Any]],
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    delta_timeout: float = _STREAM_DELTA_TIMEOUT,
    feature: str = "unknown",
    call_site: str | None = None,
) -> AsyncIterator[str]:
    """Stream text deltas behind the budget guard + an inter-token wall-clock cap.

    `asyncio.wait_for` can't wrap an async generator, so each token is awaited with its own
    `delta_timeout` — a stalled upstream stream can't hang uncapped. Spend is reconciled + an
    `llm_usage` row written once the stream ends for ANY reason (normal end, client disconnect,
    cancellation, timeout) via the `finally` block, with a best-effort estimate when a cut-off stream
    reports no usage — so an aborted stream can never slip past the daily budget.
    """
    backend = get_claude_backend()
    settings = get_settings()
    cap = max_tokens or settings.llm_max_output_tokens
    billed = getattr(backend, "mode", None) == "api"
    resolved_model = _resolve_model(model)
    input_chars = len(_flatten_system_to_str(system)) + sum(len(str(m.get("content", ""))) for m in messages)

    reservation = await llm_budget.reserve(
        feature=feature,
        model=resolved_model,
        call_site=call_site,
        billed=billed,
        estimate_cents=_reserve_cents(resolved_model, cap, input_chars),
    )

    final_usage: dict[str, int] = {}
    chars = 0

    async def _capture(completion: ClaudeCompletion) -> None:
        final_usage.update(completion.usage)

    agen = backend.stream_text(
        system=system,
        messages=messages,
        max_tokens=cap,
        model=model,
        temperature=temperature,
        on_complete=_capture,
    )
    try:
        while True:
            try:
                delta = await asyncio.wait_for(agen.__anext__(), timeout=delta_timeout)
            except StopAsyncIteration:
                break
            chars += len(delta)
            yield delta
    finally:
        usage = final_usage or {"output_tokens": chars // _CHARS_PER_TOKEN}
        await llm_budget.settle(
            reservation,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            actual_cents=_actual_cents(resolved_model, usage),
            status="ok",
        )
        try:
            await agen.aclose()  # cancel the upstream call on early exit
        except Exception:
            pass
