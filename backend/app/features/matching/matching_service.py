"""Matching business logic: run the matcher (once per diagnostic), cache the matches, serve the reads.

Two entry styles:
- `MatchingService` (request-scoped): the read paths (account matches) and the operator-triggered
  re-matches (a product changed, or recompute-all). The reads never call the LLM; the recomputes do, but
  per owner in their own short sessions (the request session is never held during a model call).
- `recompute_for_user(...)` (module-level): the per-diagnostic match. It loads the owner's stored
  business picture + the live catalogue, runs the matcher (no DB session held during the call), and
  replaces his cached matches. Returns the matched products so the diagnostic can assemble its report.

Matching is now a model judgment (the tag-based matcher), so a re-match spends a small number of tokens;
it is budget-capped (the global daily kill-switch in `guarded_call`) and, on a product change, only run
for owners whose stored picture plausibly touches the changed product's tags (a keyword pre-filter).
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.matching import nodes
from app.agents.matching.graph import matcher_graph
from app.core import jobs
from app.db.models.product import Product
from app.db.session import async_session_factory
from app.features.matching.matching_repository import MatchingRepository

logger = logging.getLogger(__name__)

# A bound on owners re-matched in one recompute pass; the real spend cap is the global daily kill-switch.
_RECOMPUTE_MAX_OWNERS = 500


def _english(content: dict[str, Any] | None) -> dict[str, str]:
    slice_ = (content or {}).get("en") or {}
    return {"title": str(slice_.get("title", "")), "what": str(slice_.get("what", ""))}


def _flat_cost(pricing: dict[str, Any] | None) -> int:
    pricing = pricing or {}
    if pricing.get("type") == "flat":
        return max(int(pricing.get("credits", 0) or 0), 0)
    return 0  # metered pricing is shown on the product card, not in the matches list


def _matched_product_dict(product: Product) -> dict[str, Any]:
    return {"slug": product.slug, **_english(product.content), "cost_credits": _flat_cost(product.pricing)}


def _catalogue_payload(products: list[Product]) -> list[dict[str, Any]]:
    """The live catalogue as the matcher reads it: each product's slug + its plain-language work tags."""
    return [{"slug": p.slug, "tags": list(p.match_tags or [])} for p in products]


async def run_matcher(topics: dict[str, Any], catalogue: list[dict[str, Any]]) -> list[str]:
    """Invoke the matcher graph (validated, fallback-guarded inside) and return the matching slugs."""
    try:
        result = await matcher_graph.ainvoke({"topics": topics, "catalogue": catalogue})
        matches = result.get("matches")
        if isinstance(matches, list):
            return [str(s) for s in matches]
    except Exception as exc:  # noqa: BLE001 — final guard; the node degrades internally, this catches the graph
        logger.warning("Matcher graph failed, using the keyword fallback: %s", exc)
    return nodes.keyword_fallback(topics, catalogue)


class MatchingService:
    def __init__(self, repository: MatchingRepository) -> None:
        self._repo = repository

    # ── reads (no LLM, no tokens) ──
    async def account_matches(self, *, user_id: uuid.UUID) -> list[dict[str, Any]]:
        # Read-path backstop: a match is only ever shown while a live completed diagnostic backs it, so an
        # orphaned cache row (from a deletion path that bypassed the reconcile, or a direct DB edit) can
        # never surface in the account or the report block.
        if not await self._repo.has_completed_diagnostic(user_id):
            return []
        products = await self._repo.matched_products_for_user(user_id)
        return [_matched_product_dict(p) for p in products]

    async def has_diagnostic(self, user_id: uuid.UUID) -> bool:
        """Whether the owner has run a diagnostic at all (forks the account empty state)."""
        return await self._repo.has_completed_diagnostic(user_id)

    # ── operator-triggered re-matches (LLM per owner; budget-capped, own sessions) ──
    async def recompute_for_product(self, product_id: uuid.UUID) -> int:
        """Re-match existing owners against a changed/added LIVE product, pre-filtered by its tag keywords
        (only owners whose picture plausibly touches it get a matcher call). Returns owners re-matched."""
        product = await self._repo.get_product(product_id)
        if product is None or not product.is_active or product.status != "live":
            return 0
        keywords = nodes.tag_keywords(product.match_tags)
        owners = await self._repo.owners_with_latest_picture()
        count = 0
        for user_id, session_id, topics in owners[:_RECOMPUTE_MAX_OWNERS]:
            haystack = " ".join(str(v or "") for v in (topics or {}).values()).lower()
            if keywords and not any(keyword in haystack for keyword in keywords):
                continue  # pre-filter: this owner's picture cannot touch the changed product
            await recompute_for_user(user_id, session_id)
            count += 1
        logger.info("Matching recompute_for_product %s: re-matched %d owners", product_id, count)
        return count

    async def recompute_all(self) -> int:
        """Re-match every owner against the live catalogue (the manual operator action). Budget-capped."""
        owners = await self._repo.owners_with_latest_picture()
        if len(owners) > _RECOMPUTE_MAX_OWNERS:
            logger.warning(
                "Matching recompute_all: %d owners exceeds the cap; re-matching the first %d only",
                len(owners), _RECOMPUTE_MAX_OWNERS,
            )
        count = 0
        for user_id, session_id, _topics in owners[:_RECOMPUTE_MAX_OWNERS]:
            await recompute_for_user(user_id, session_id)
            count += 1
        logger.info("Matching recompute_all: re-matched %d owners", count)
        return count


# ── the per-diagnostic match (the path the diagnostic completion hook calls) ──
async def recompute_for_user(
    user_id: uuid.UUID, source_session_id: uuid.UUID
) -> list[dict[str, Any]]:
    """Match one owner's stored business picture against the live catalogue and cache the result.

    Self-contained (its own sessions + commit). The matcher call runs with NO DB session held. A
    retired/anonymous session or any failure simply yields no matches; it never raises to the caller.
    Returns the matched products (own approved copy) so the diagnostic can assemble its report.
    """
    async with async_session_factory() as s:
        repo = MatchingRepository(s)
        session = await repo.load_session(source_session_id)
        if session is None or session.user_id != user_id:
            return []
        topics = (session.shared_memory or {}).get("topics") or {}
        products = await repo.active_products()

    catalogue = _catalogue_payload(products)
    id_by_slug = {p.slug: p.id for p in products}
    dict_by_slug = {p.slug: _matched_product_dict(p) for p in products}
    order = [p.slug for p in products]

    matched_slugs = await run_matcher(topics, catalogue)  # no DB session held during the LLM call
    matched_set = {slug for slug in matched_slugs if slug in id_by_slug}

    async with async_session_factory() as s:
        repo = MatchingRepository(s)
        await repo.set_user_matches(
            user_id, [id_by_slug[slug] for slug in order if slug in matched_set], source_session_id
        )
        await s.commit()
    return [dict_by_slug[slug] for slug in order if slug in matched_set]


# ── keep the cache honest after a diagnostic is deleted (runs in the caller's session) ──
async def refresh_matches_after_delete(session: AsyncSession, user_id: uuid.UUID) -> None:
    """After a diagnostic delete, reconcile the owner's match cache.

    If no completed diagnostic remains, the matches describe a business picture he has erased, so clear
    them (free, in the caller's transaction). If a survivor remains, the cached matches may have come
    from the deleted session, so clear them and re-match the latest survivor in the BACKGROUND (its own
    session, so no model call is held inside the delete transaction). Best-effort by contract: the
    deletion itself must never be undone by a matching hiccup.
    """
    repo = MatchingRepository(session)
    await repo.delete_matches_for_user(user_id)
    if not await repo.has_completed_diagnostic(user_id):
        return
    survivor = await repo.latest_completed_session_id_for_user(user_id)
    if survivor is not None:
        jobs.spawn(survivor, lambda: recompute_for_user(user_id, survivor))
