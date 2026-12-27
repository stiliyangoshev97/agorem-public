"""DB access for AI Agreements: the owner-scoped contract_evaluations table + app_settings reads.

Flush, never commit inside the simple writes; the service owns the commit boundary for the charge, and
the execute/settle step runs on its own fresh session (mirroring products). Reads are ownership-scoped.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.app_settings import AppSetting
from app.db.models.contract_evaluation import ContractEvaluation
from app.db.models.product import Product


class AiAgreementsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def flush(self) -> None:
        await self._session.flush()

    async def get_setting(self, key: str) -> Any | None:
        return await self._session.scalar(select(AppSetting.value).where(AppSetting.key == key))

    async def get_product(self, slug: str) -> Product | None:
        """The Product row for a slug, so the scan path can enforce the identity-based lifecycle gate (this
        product has its own run path and does not pass through products_service.run). None if not seeded."""
        return await self._session.scalar(select(Product).where(Product.slug == slug))

    # ── writes ──
    async def add(self, evaluation: ContractEvaluation) -> ContractEvaluation:
        self._session.add(evaluation)
        await self._session.flush()
        return evaluation

    # ── reads ──
    async def get_for_user(self, evaluation_id: uuid.UUID, user_id: uuid.UUID) -> ContractEvaluation | None:
        return await self._session.scalar(
            select(ContractEvaluation).where(
                ContractEvaluation.id == evaluation_id, ContractEvaluation.user_id == user_id
            )
        )

    async def lock_for_user(self, evaluation_id: uuid.UUID, user_id: uuid.UUID) -> ContractEvaluation | None:
        """Row-locked owner read (FOR UPDATE): serialises the staged-upload pending->running claim so a
        double-submit cannot run the graph twice on one charge."""
        return await self._session.scalar(
            select(ContractEvaluation)
            .where(ContractEvaluation.id == evaluation_id, ContractEvaluation.user_id == user_id)
            .with_for_update()
        )

    async def get_by_id(self, evaluation_id: uuid.UUID) -> ContractEvaluation | None:
        return await self._session.scalar(
            select(ContractEvaluation).where(ContractEvaluation.id == evaluation_id)
        )

    async def list_succeeded_for_user(
        self, user_id: uuid.UUID, *, limit: int, offset: int = 0
    ) -> list[ContractEvaluation]:
        return list(
            await self._session.scalars(
                select(ContractEvaluation)
                .where(
                    ContractEvaluation.user_id == user_id,
                    ContractEvaluation.status == "succeeded",
                )
                .order_by(ContractEvaluation.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )

    async def list_stranded(self, *, older_than: datetime) -> list[ContractEvaluation]:
        """Evaluations stuck mid-flight (charged but never settled) past the cutoff, for the boot sweep."""
        return list(
            await self._session.scalars(
                select(ContractEvaluation).where(
                    ContractEvaluation.status.in_(("pending", "running")),
                    ContractEvaluation.cost_credits > 0,
                    ContractEvaluation.created_at < older_than,
                )
            )
        )

    async def count_uploads_since(self, user_id: uuid.UUID, since: datetime) -> int:
        """Uploads this owner made in the window, for the per-owner daily upload cap (the upload action
        is free, so credits do not bound it)."""
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(ContractEvaluation)
                .where(
                    ContractEvaluation.user_id == user_id,
                    ContractEvaluation.source == "upload",
                    ContractEvaluation.created_at >= since,
                )
            )
            or 0
        )

    async def delete_abandoned_uploads(self, *, older_than: datetime) -> int:
        """Retention purge: delete uploads brought in but never evaluated (pending, source='upload',
        un-charged) past the window. Succeeded/paid uploads and their stored bytes are kept (re-open +
        signing depend on them). Returns the number of rows removed."""
        result = await self._session.execute(
            delete(ContractEvaluation).where(
                ContractEvaluation.status == "pending",
                ContractEvaluation.source == "upload",
                ContractEvaluation.cost_credits == 0,
                ContractEvaluation.created_at < older_than,
            )
        )
        return result.rowcount or 0
