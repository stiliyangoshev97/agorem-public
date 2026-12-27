"""DB access for Matching: the user_product_match cache + the reads it needs (latest pictures, products).

Flush/execute, never commit (request paths commit at the boundary; the background recompute manages its
own session + commit). Cache reads are ownership-scoped by user_id. The catalogue read filters
`products.is_active` AND `status='live'`, so only live products are ever matched, and a retired product
never surfaces as a match even if a stale cache row remains.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.diagnostic import STATUS_COMPLETED, DiagnosticSession
from app.db.models.matching import UserProductMatch
from app.db.models.product import Product


class MatchingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    # ── source data ──
    async def load_session(self, session_id: uuid.UUID) -> DiagnosticSession | None:
        return await self._session.scalar(
            select(DiagnosticSession).where(DiagnosticSession.id == session_id)
        )

    async def active_products(self) -> list[Product]:
        """The recommendation pool: only LIVE products are matched, so a draft or coming_soon product is
        never recommended in a report (it surfaces only once it goes live, on the next recompute)."""
        return list(
            await self._session.scalars(
                select(Product)
                .where(Product.is_active.is_(True), Product.status == "live")
                .order_by(Product.sort_order, Product.slug)
            )
        )

    async def get_product(self, product_id: uuid.UUID) -> Product | None:
        return await self._session.scalar(select(Product).where(Product.id == product_id))

    async def latest_completed_session_id_for_user(self, user_id: uuid.UUID) -> uuid.UUID | None:
        """The owner's most recent completed diagnostic id (the picture his matches come from)."""
        return await self._session.scalar(
            select(DiagnosticSession.id)
            .where(
                DiagnosticSession.user_id == user_id,
                DiagnosticSession.status == STATUS_COMPLETED,
            )
            .order_by(DiagnosticSession.completed_at.desc())
            .limit(1)
        )

    async def owners_with_latest_picture(self) -> list[tuple[uuid.UUID, uuid.UUID, dict[str, Any]]]:
        """(user_id, latest completed session id, topics) per owner, newest completed first.

        The basis for the manual / product-change re-match: one entry per owner, his most recent
        business picture, so a re-match never re-interviews him.
        """
        rows = await self._session.execute(
            select(DiagnosticSession.user_id, DiagnosticSession.id, DiagnosticSession.shared_memory)
            .where(
                DiagnosticSession.status == STATUS_COMPLETED,
                DiagnosticSession.user_id.isnot(None),
            )
            .order_by(DiagnosticSession.user_id, DiagnosticSession.completed_at.desc())
            .distinct(DiagnosticSession.user_id)
        )
        return [(r[0], r[1], (r[2] or {}).get("topics") or {}) for r in rows.all()]

    # ── cache writes ──
    async def set_user_matches(
        self,
        user_id: uuid.UUID,
        product_ids: list[uuid.UUID],
        source_session_id: uuid.UUID | None,
    ) -> None:
        """Replace the owner's matches with exactly the matched products (one row each, fits=true).

        Delete-then-insert keeps it simple and correct: a user has few matches, and a row's presence is
        the whole signal now (no score to preserve). Flush only; the caller's boundary commits.
        """
        await self._session.execute(
            sql_delete(UserProductMatch).where(UserProductMatch.user_id == user_id)
        )
        for product_id in product_ids:
            self._session.add(
                UserProductMatch(
                    user_id=user_id,
                    product_id=product_id,
                    fits=True,
                    source_session_id=source_session_id,
                )
            )
        await self._session.flush()

    async def delete_matches_for_user(self, user_id: uuid.UUID) -> None:
        """Drop the owner's whole match cache (he deleted the diagnostic those matches came from)."""
        await self._session.execute(
            sql_delete(UserProductMatch).where(UserProductMatch.user_id == user_id)
        )
        await self._session.flush()

    # ── cache reads (ownership-scoped) ──
    async def has_completed_diagnostic(self, user_id: uuid.UUID) -> bool:
        """Whether this owner has any `completed` diagnostic session.

        Drives the account empty-state fork: a true here means "ran the diagnostic, nothing matched"
        (the honest "nothing fits yet"); a false means "never ran one" (an invitation, not a verdict).
        """
        found = await self._session.scalar(
            select(DiagnosticSession.id)
            .where(
                DiagnosticSession.user_id == user_id,
                DiagnosticSession.status == STATUS_COMPLETED,
            )
            .limit(1)
        )
        return found is not None

    async def matched_products_for_user(self, user_id: uuid.UUID) -> list[Product]:
        """The LIVE products that FIT this user, in catalogue display order (sort_order, then slug).
        Filtering on `status='live'` (not just `is_active`) means a coming_soon product never appears in a
        report or the account, even if a stale cache row remains from when it was live."""
        return list(
            await self._session.scalars(
                select(Product)
                .join(UserProductMatch, UserProductMatch.product_id == Product.id)
                .where(
                    UserProductMatch.user_id == user_id,
                    UserProductMatch.fits.is_(True),
                    Product.is_active.is_(True),
                    Product.status == "live",
                )
                .order_by(Product.sort_order, Product.slug)
            )
        )
