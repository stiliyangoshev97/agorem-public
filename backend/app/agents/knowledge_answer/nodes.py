"""knowledge_answer: stream a grounded answer token-by-token, or honestly decline. Pure async, no DB.

`stream_answer` branches in code: no retrieved chunks -> yield the honest "I don't know, contact the
owner" (a delivered answer, no model call, charged like any answer); otherwise stream one Haiku call
grounded ONLY in the chunks, in the asker's language (temperature 0, deterministic). A model failure or
budget block raises `KnowledgeAnswerError`, which the service treats as a system failure (marks `failed`,
charge stands, no auto-refund per 0.97.0; the asker still gets the safe fallback), exactly as the contract
reader keeps the charge on a failed scan. The final
de-dash guarantee runs in the service over the full streamed text.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator

from app.agents.hard_rules import sanitize_voice
from app.agents.knowledge_answer import prompts
from app.config import get_settings
from app.core.claude_client import LLMBudgetExceeded, guarded_call, guarded_stream

logger = logging.getLogger(__name__)

_SUGGESTED_TIMEOUT = 45.0
_SUGGESTED_MAX_TOKENS = 300
_DECLINE_MAX_TOKENS = 200  # a no-chunk decline is one or two short sentences, in the asker's language
_MODERATION_TIMEOUT = 30.0
_MODERATION_MAX_TOKENS = 16


class KnowledgeAnswerError(Exception):
    """A genuine system failure composing an answer (model error / timeout / budget). The service
    marks the answer `failed` (the charge stands, no auto-refund per 0.97.0) and returns the safe
    fallback; it is never a guessed answer and never a 5xx."""


async def stream_answer(
    question: str, history: list[dict], chunks: list[str], *, max_tokens: int
) -> AsyncIterator[str]:
    """Stream the grounded answer token-by-token (Haiku, temperature 0), in the asker's language. With no
    retrieved chunks, stream the honest decline via a short dedicated model call so it too is in the asker's
    language (fixed English `NO_ANSWER_MESSAGE` only as the fallback if that call fails). A model/budget
    failure on the grounded answer raises `KnowledgeAnswerError`, which the service treats as a system
    failure (charged, safe fallback)."""
    question = (question or "").strip()
    history = history or []

    if not (chunks or []):
        async for delta in _stream_decline(question):
            yield delta
        return

    try:
        async for delta in guarded_stream(
            system=prompts.answer_system(),
            messages=[{"role": "user", "content": prompts.answer_user(question, history, chunks)}],
            model=get_settings().knowledge_answer_model,
            max_tokens=int(max_tokens or 700),
            temperature=0.0,  # deterministic: answer strictly from the retrieved chunks, never improvise
            feature="knowledge_assistant",
            call_site="answer",
        ):
            yield delta
    except LLMBudgetExceeded as exc:
        raise KnowledgeAnswerError("budget") from exc
    except KnowledgeAnswerError:
        raise
    except Exception as exc:  # noqa: BLE001 — any model/transport failure is a system failure (marked failed, charge stands)
        raise KnowledgeAnswerError("answer_failed") from exc


async def _stream_decline(question: str) -> AsyncIterator[str]:
    """Stream the honest 'I don't have that' decline in the asker's language (one short model call). The
    decline is a delivered answer, so any failure falls back to the fixed English `NO_ANSWER_MESSAGE`
    rather than raising; the asker always gets an honest decline."""
    streamed = False
    try:
        async for delta in guarded_stream(
            system=prompts.decline_system(),
            messages=[{"role": "user", "content": prompts.decline_user(question)}],
            model=get_settings().knowledge_answer_model,
            max_tokens=_DECLINE_MAX_TOKENS,
            temperature=0.0,
            feature="knowledge_assistant",
            call_site="decline",
        ):
            streamed = True
            yield delta
    except Exception as exc:  # noqa: BLE001 — the decline must always deliver; fall back to the fixed line
        logger.warning("in-language decline failed; using the fixed decline: %s", exc)
        if not streamed:
            yield prompts.NO_ANSWER_MESSAGE


async def classify_source_text(text: str) -> str:
    """Screen one source for clearly illegal or abusive content. Returns 'ok' | 'illegal'.

    One cheap closed-set call on `moderation_model` (the Haiku the diagnostic's `classify_picture` uses).
    FAIL-OPEN: any outage, budget block, or unparseable response returns 'ok', so a screening hiccup never
    blocks a legitimate owner (the add is already charged and abuse is otherwise bounded).
    """
    text = (text or "").strip()
    if not text:
        return "ok"
    try:
        completion = await guarded_call(
            system=prompts.source_moderation_system(),
            user_text=prompts.source_moderation_user(text),
            model=get_settings().moderation_model,
            max_tokens=_MODERATION_MAX_TOKENS,
            temperature=0.0,
            timeout=_MODERATION_TIMEOUT,
            feature="knowledge_assistant",
            call_site="source_moderation",
        )
    except Exception as exc:  # noqa: BLE001 — fail-open: a screen outage never blocks a legitimate owner
        logger.warning("source moderation failed open (ok): %s", exc)
        return "ok"
    return _parse_classification(completion.text)


def _parse_classification(raw: str) -> str:
    """Best-effort extraction of {"classification": "ok" | "illegal"}; anything else fails open to 'ok'."""
    raw = (raw or "").strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return "ok"
    try:
        data = json.loads(raw[start : end + 1])
    except (json.JSONDecodeError, TypeError):
        return "ok"
    value = data.get("classification") if isinstance(data, dict) else None
    return value if value in prompts.MODERATION_CLASSES else "ok"


def _parse_questions(raw: str, count: int) -> list[str]:
    """Tolerant: prefer a JSON array, else fall back to non-empty lines (strip bullets/numbering)."""
    raw = (raw or "").strip()
    if not raw:
        return []
    start, end = raw.find("["), raw.rfind("]")
    if start != -1 and end > start:
        try:
            arr = json.loads(raw[start : end + 1])
            items = [str(q).strip() for q in arr if str(q).strip()]
            if items:
                return items[:count]
        except (json.JSONDecodeError, TypeError):
            pass
    lines: list[str] = []
    for line in raw.splitlines():
        cleaned = re.sub(r'^\s*(?:[-*•]|\d+[.)])\s*', "", line).strip().strip('"')
        if cleaned:
            lines.append(cleaned)
    return lines[:count]


async def generate_suggested_questions(sample_text: str, *, count: int) -> list[str]:
    """One Haiku call: a handful of likely questions from a capped sample of the base. Best-effort; an
    empty list on any failure (it never blocks the embed it is bundled with)."""
    sample_text = (sample_text or "").strip()
    if not sample_text or count <= 0:
        return []
    try:
        completion = await guarded_call(
            system=prompts.suggested_system(),
            user_text=prompts.suggested_user(sample_text, count),
            model=get_settings().knowledge_answer_model,
            max_tokens=_SUGGESTED_MAX_TOKENS,
            temperature=0.3,
            timeout=_SUGGESTED_TIMEOUT,
            feature="knowledge_assistant",
            call_site="suggested_questions",
        )
    except Exception as exc:  # noqa: BLE001 — bundled + best-effort; never breaks the embed
        logger.warning("suggested-questions generation failed: %s", exc)
        return []
    return [sanitize_voice(q) for q in _parse_questions(completion.text, count) if q.strip()][:count]
