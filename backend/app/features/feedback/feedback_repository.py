"""DB access for the feedback channel: the product_feedback table + the should-prompt read.

Flush, never commit (the request boundary owns the transaction). Like the My Products read, this touches
shared tables directly (product_runs, contract_evaluations, products, users, app_settings) to compute the
post-use prompt and to project the operator inbox, avoiding a feature-to-feature service cycle.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.app_settings import AppSetting
from app.db.models.feedback import ProductFeedback
from app.db.models.product import Product
from app.db.models.user import User


class FeedbackRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def flush(self) -> None:
        await self._session.flush()

    async def get_setting(self, key: str) -> Any | None:
        return await self._session.scalar(select(AppSetting.value).where(AppSetting.key == key))

    async def get_product_by_slug(self, slug: str) -> Product | None:
        return await self._session.scalar(select(Product).where(Product.slug == slug))

    async def get_user(self, user_id: uuid.UUID) -> User | None:
        return await self._session.scalar(select(User).where(User.id == user_id))

    # ── client submit ──
    async def create(self, feedback: ProductFeedback) -> ProductFeedback:
        self._session.add(feedback)
        await self._session.flush()
        return feedback

    async def recent_duplicate(
        self,
        *,
        user_id: uuid.UUID,
        product_id: uuid.UUID,
        kind: str,
        message: str,
        within_hours: int = 24,
    ) -> ProductFeedback | None:
        """The newest identical submission by this user for the same product + kind + exact (already
        sanitised) message within the window, or None. Backs the idempotent duplicate guard: a double-click
        or a repeated note never creates a second row (and never sends a second operator email)."""
        cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=within_hours)
        return await self._session.scalar(
            select(ProductFeedback)
            .where(
                ProductFeedback.user_id == user_id,
                ProductFeedback.product_id == product_id,
                ProductFeedback.kind == kind,
                ProductFeedback.message == message,
                ProductFeedback.created_at >= cutoff,
            )
            .order_by(ProductFeedback.created_at.desc())
            .limit(1)
        )

    # ── operator inbox (read + acknowledge) ──
    async def list_feedback(
        self, *, limit: int, offset: int, kind: str | None, unviewed: bool
    ) -> list[tuple[ProductFeedback, Product | None, str | None]]:
        """One page of feedback (newest first), over-fetched by one so the service can set has_more, each
        with its product (for the title, may be null if deleted) and the submitting user's email."""
        stmt = (
            select(ProductFeedback, Product, User.email)
            .outerjoin(Product, Product.id == ProductFeedback.product_id)
            .outerjoin(User, User.id == ProductFeedback.user_id)
        )
        if kind is not None:
            stmt = stmt.where(ProductFeedback.kind == kind)
        if unviewed:
            stmt = stmt.where(ProductFeedback.viewed.is_(False))
        stmt = stmt.order_by(ProductFeedback.created_at.desc()).limit(limit + 1).offset(offset)
        rows = await self._session.execute(stmt)
        return [(r[0], r[1], r[2]) for r in rows.all()]

    async def count_unviewed(self) -> int:
        return int(
            await self._session.scalar(
                select(func.count()).select_from(ProductFeedback).where(ProductFeedback.viewed.is_(False))
            )
            or 0
        )

    async def get_by_id(self, feedback_id: uuid.UUID) -> ProductFeedback | None:
        return await self._session.scalar(
            select(ProductFeedback).where(ProductFeedback.id == feedback_id)
        )

    async def mark_viewed(self, feedback: ProductFeedback, *, viewed: bool) -> None:
        feedback.viewed = viewed
        feedback.viewed_at = datetime.now(tz=timezone.utc) if viewed else None
        await self._session.flush()
