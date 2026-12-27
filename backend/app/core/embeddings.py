"""Single entry point for retrieval embeddings — OpenAI, budget-guarded, with an offline seam.

The ONE non-Anthropic AI in Agorem, used SOLELY to turn the Knowledge Assistant's sources and questions
into vectors for pgvector retrieval. It never generates or reasons. OpenAI `text-embedding-3-small`
(1536-dim) is the only model; there is no subscription path for embeddings (api-billed in dev + prod),
so the cost is priced into the product's embed charge.

Every call routes through `guarded_embed`, which reserves an estimated cost in `core/llm_budget` (so the
GLOBAL daily LLM kill-switch covers embeddings too), runs the OpenAI call under a wall-clock cap, and
settles with the real token count + one `llm_usage` row (model = the embedding model). Offline smokes
inject a `FakeEmbeddings` backend via `set_embeddings_backend` (deterministic vectors, no network, €0),
mirroring the Claude client's fake-injection seam.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math

from app.config import get_settings
from app.core import llm_budget
from app.core.llm_budget import LLMBudgetExceeded  # re-exported: callers degrade this gracefully

__all__ = [
    "EMBEDDING_DIM",
    "LLMBudgetExceeded",
    "guarded_embed",
    "FakeEmbeddings",
    "get_embeddings_backend",
    "set_embeddings_backend",
    "reset_embeddings_backend",
]

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 1536  # OpenAI text-embedding-3-small; must match the pgvector column + the migration
_EMBED_TIMEOUT = 30.0
_CHARS_PER_TOKEN = 4
# OpenAI text-embedding-3-small: ~$0.02 / Mtok input (no output). In euro cents per Mtok (treating $1 ~ €1,
# the conservative direction for a spend guard): 2 cents / Mtok. So tiny it rounds to ~0 at our caps, but
# every call is still recorded and subject to the kill-switch.
_EMBED_CENTS_PER_MTOK = 2.0


def _est_tokens(texts: list[str]) -> int:
    return math.ceil(sum(len(t) for t in texts) / _CHARS_PER_TOKEN)


def _cents(tokens: int) -> int:
    return math.ceil(tokens / 1_000_000 * _EMBED_CENTS_PER_MTOK)


# ───────────────────────────────────────────────────────────────────
# Backend A — OpenAI embeddings API (dev + prod; the only real backend)
# ───────────────────────────────────────────────────────────────────
class _OpenAIEmbeddingsBackend:
    mode = "openai"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.openai_api_key:
            raise RuntimeError(
                "The Knowledge Assistant requires OPENAI_API_KEY for retrieval embeddings "
                "(retrieval only; never generation)."
            )
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_embedding_model

    async def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        """Return (vectors, total_tokens). The vectors are in input order."""
        response = await self._client.embeddings.create(model=self._model, input=texts)
        vectors = [list(item.embedding) for item in response.data]
        tokens = int(getattr(getattr(response, "usage", None), "total_tokens", 0) or 0)
        return vectors, tokens


# ───────────────────────────────────────────────────────────────────
# Backend B — FakeEmbeddings (offline smokes; deterministic, free)
# ───────────────────────────────────────────────────────────────────
class FakeEmbeddings:
    """Deterministic, network-free embeddings for offline smokes. The same text always yields the same
    unit vector, and similar texts that share words land near each other, so retrieval is testable without
    a real model or any spend. NOT for production (it is a hashing toy, not a semantic embedder)."""

    mode = "fake"

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self._dim = dim

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        # Hash each lowercased word into the vector space; bag-of-words so shared words → closer cosine.
        for word in (text or "").lower().split():
            h = int(hashlib.sha256(word.encode("utf-8")).hexdigest(), 16)
            idx = h % self._dim
            vec[idx] += 1.0 + (h % 7) / 7.0
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            vec[0] = 1.0  # avoid a zero vector (cosine distance is undefined for it)
            return vec
        return [v / norm for v in vec]

    async def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        return [self._vector(t) for t in texts], _est_tokens(texts)


# ───────────────────────────────────────────────────────────────────
# Backend factory + injection seam
# ───────────────────────────────────────────────────────────────────
_backend: object | None = None


def get_embeddings_backend() -> object:
    """The per-process embeddings backend (OpenAI). Built lazily, so the app boots without a key; only a
    real embed call raises if the key is missing."""
    global _backend
    if _backend is None:
        _backend = _OpenAIEmbeddingsBackend()
    return _backend


def set_embeddings_backend(backend: object) -> None:
    """Override the backend (offline smokes inject FakeEmbeddings — deterministic + free)."""
    global _backend
    _backend = backend


def reset_embeddings_backend() -> None:
    """Clear the singleton (tests)."""
    global _backend
    _backend = None


async def guarded_embed(
    texts: list[str], *, feature: str = "unknown", call_site: str | None = None
) -> list[list[float]]:
    """Embed `texts` behind the daily budget guard + a wall-clock cap; one `llm_usage` row per call.

    Reserves an estimate before the call (real backend only; the fake accrues €0), reconciles to the real
    token count after, and records the call against the global kill-switch + ledger. Raises
    `LLMBudgetExceeded` (kill-switch on or ceiling reached) before any spend, and `asyncio.TimeoutError`
    if the call exceeds the cap. Returns 1536-dim vectors in input order. An empty `texts` returns `[]`.
    """
    if not texts:
        return []
    backend = get_embeddings_backend()
    billed = getattr(backend, "mode", None) == "openai"
    model = get_settings().openai_embedding_model

    reservation = await llm_budget.reserve(
        feature=feature,
        model=model,
        call_site=call_site,
        billed=billed,
        estimate_cents=_cents(_est_tokens(texts)),
    )
    try:
        vectors, tokens = await asyncio.wait_for(backend.embed(texts), timeout=_EMBED_TIMEOUT)
    except BaseException:
        await llm_budget.settle(reservation, actual_cents=0, status="error")
        raise
    await llm_budget.settle(
        reservation, input_tokens=tokens, output_tokens=0, actual_cents=_cents(tokens), status="ok"
    )
    if any(len(v) != EMBEDDING_DIM for v in vectors):
        raise RuntimeError("embedding dimension mismatch")
    return vectors
