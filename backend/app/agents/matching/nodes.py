"""Pure node for the product matcher: select which live products the business fits.

One `guarded_call` (small output cap, temperature 0) returns the slug list; closed-set validation drops
any slug not in the catalogue, so a hallucinated or non-live product can never surface and an empty
parse is an honest no-match. On any parse / LLM / budget failure a deterministic keyword fallback (the
product tags' own keywords vs the business prose) selects matches instead, so a completed diagnostic is
never blocked. The node never raises. The output is internal data, so it does NOT pass the voice gate.
"""

from __future__ import annotations

import json
import logging
import re

from app.agents.matching import prompts
from app.agents.matching.state import MatchState
from app.config import get_settings
from app.core.claude_client import guarded_call

logger = logging.getLogger(__name__)

_MAX_TOKENS = 200
_TIMEOUT = 30.0
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)

# Short, common words carry no signal; drop them before deriving a tag's keywords for the offline fallback.
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "into", "from", "your", "their", "them", "they",
        "when", "what", "before", "after", "over", "about", "each", "every", "some", "any", "are",
        "its", "you", "what", "work", "thing", "things", "other", "more", "have", "make", "made",
    }
)


def tag_keywords(tags: list[str] | None) -> set[str]:
    """The distinctive keywords of a product's tags (lowercased words of 4+ chars, stopwords dropped).

    Used by the offline fallback and the product-add re-match pre-filter. Generic: it works for any
    future product from its authored tags, with no per-slug map to maintain.
    """
    out: set[str] = set()
    for tag in tags or []:
        for word in re.findall(r"[a-z]{4,}", str(tag).lower()):
            if word not in _STOPWORDS:
                out.add(word)
    return out


def _haystack(topics: dict | None) -> str:
    return " ".join(str(v or "") for v in (topics or {}).values()).lower()


def keyword_fallback(topics: dict | None, catalogue: list[dict] | None) -> list[str]:
    """Deterministic offline matcher: a product matches when any of its tag keywords appears in the
    business prose. Lower fidelity than the model, but it keeps the report honest and free when the LLM
    is unavailable. Preserves catalogue order."""
    haystack = _haystack(topics)
    matched: list[str] = []
    for product in catalogue or []:
        slug = str(product.get("slug") or "").strip().lower()
        if not slug:
            continue
        keywords = tag_keywords(product.get("tags"))
        if keywords and any(keyword in haystack for keyword in keywords):
            matched.append(slug)
    return matched


def _parse(text: str) -> dict | None:
    match = _JSON_RE.search(text or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _validate(raw: dict | None, catalogue: list[dict]) -> list[str] | None:
    """Keep only slugs that are real catalogue slugs; dedupe; preserve catalogue order.

    Returns None when the model output is not the expected shape (a parse miss, which triggers the
    keyword fallback); returns a list (possibly empty) when it parsed, where empty is an honest no-match.
    """
    if not isinstance(raw, dict):
        return None
    returned = raw.get("matches")
    if not isinstance(returned, list):
        return None
    picked = {str(s).strip().lower() for s in returned if isinstance(s, str)}
    order = [str(p.get("slug") or "").strip().lower() for p in catalogue]
    return [slug for slug in order if slug and slug in picked]


async def match(state: MatchState) -> dict:
    """Select which live products the business fits (LLM), falling back to keyword matching on failure."""
    topics = state.get("topics") or {}
    catalogue = state.get("catalogue") or []
    if not catalogue:
        return {"matches": []}

    try:
        completion = await guarded_call(
            system=prompts.SYSTEM,
            user_text=prompts.user(topics, catalogue),
            model=get_settings().diagnostic_model,
            max_tokens=_MAX_TOKENS,
            temperature=0,  # deterministic: same picture + catalogue, same matches (reproducible eval)
            timeout=_TIMEOUT,
            feature="matching",
            call_site="matcher",
        )
    except Exception as exc:  # noqa: BLE001 — matching is best-effort; degrade to the keyword fallback
        logger.warning("Matcher call failed, using the keyword fallback: %s", exc)
        return {"matches": keyword_fallback(topics, catalogue)}

    validated = _validate(_parse(completion.text or ""), catalogue)
    if validated is None:
        logger.warning("Matcher returned unparseable output, using the keyword fallback")
        return {"matches": keyword_fallback(topics, catalogue)}
    return {"matches": validated}
