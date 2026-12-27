"""DB access for products + runs. Flush, never commit (the service manages the charge/settle boundary).

Run reads are ownership-scoped: every lookup is filtered by user_id, so a non-owner gets nothing (404).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.product import Product, ProductRun


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


class ProductsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ── transaction control (the run lifecycle is charge-then-execute-then-settle) ──
    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    # ── products ──
    async def list_active_products(
        self, *, limit: int, offset: int, include_drafts: bool = False
    ) -> list[Product]:
        """One page of active products in the curated order. Fetches `limit + 1` so the service can set
        `has_more` without a second count query. A `draft` product is excluded unless `include_drafts`
        (the operator only): a draft is invisible to non-operators; coming_soon / beta / maintenance are
        always listed (the frontend renders them as non-runnable cards)."""
        stmt = select(Product).where(Product.is_active.is_(True))
        if not include_drafts:
            stmt = stmt.where(Product.status != "draft")
        return list(
            await self._session.scalars(
                stmt.order_by(Product.sort_order, Product.slug).limit(limit + 1).offset(offset)
            )
        )

    async def get_active_product_by_slug(
        self, slug: str, *, include_drafts: bool = False
    ) -> Product | None:
        stmt = select(Product).where(Product.slug == slug, Product.is_active.is_(True))
        if not include_drafts:
            stmt = stmt.where(Product.status != "draft")
        return await self._session.scalar(stmt)

    # ── runs ──
    async def create_run(
        self, *, product_id: uuid.UUID, user_id: uuid.UUID, input: dict, cost_credits: int
    ) -> ProductRun:
        run = ProductRun(
            product_id=product_id,
            user_id=user_id,
            input=input,
            status="pending",
            cost_credits=cost_credits,
        )
        self._session.add(run)
        await self._session.flush()
        return run

    async def mark_completed(
        self,
        run: ProductRun,
        *,
        status: str,
        output: dict | None = None,
        error: str | None = None,
        credit_transaction_id: uuid.UUID | None = None,
    ) -> None:
        run.status = status
        run.output = output
        run.error = error
        if credit_transaction_id is not None:
            run.credit_transaction_id = credit_transaction_id
        run.completed_at = _now()
        await self._session.flush()

    async def get_run_by_id(self, run_id: uuid.UUID) -> ProductRun | None:
        """Unscoped lookup for the trusted settle/sweep paths (the caller created the run)."""
        return await self._session.scalar(select(ProductRun).where(ProductRun.id == run_id))

    async def list_stranded_runs(self, *, older_than) -> list[ProductRun]:
        """Runs stuck in 'running' past the wall-clock cap (a crashed/killed run); the sweep recovers them."""
        return list(
            await self._session.scalars(
                select(ProductRun).where(ProductRun.status == "running", ProductRun.created_at < older_than)
            )
        )

    async def get_run_for_user(
        self, run_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[ProductRun, str] | None:
        """A single run + its product slug, ownership-scoped (None for a non-owner -> 404, no enumeration)."""
        row = (
            await self._session.execute(
                select(ProductRun, Product.slug)
                .join(Product, ProductRun.product_id == Product.id)
                .where(ProductRun.id == run_id, ProductRun.user_id == user_id)
            )
        ).first()
        return (row[0], row[1]) if row else None

    async def list_runs_for_user(
        self, user_id: uuid.UUID, *, limit: int
    ) -> list[tuple[ProductRun, str]]:
        rows = await self._session.execute(
            select(ProductRun, Product.slug)
            .join(Product, ProductRun.product_id == Product.id)
            .where(ProductRun.user_id == user_id)
            .order_by(ProductRun.created_at.desc())
            .limit(limit)
        )
        return [(r[0], r[1]) for r in rows.all()]
