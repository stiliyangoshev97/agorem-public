"""DB reads for the Info feature. Flush, never commit (the request boundary owns the transaction)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.info import InfoQuestion


class InfoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_active_questions(self) -> list[InfoQuestion]:
        """Active curated questions, in display order."""
        return list(
            await self._session.scalars(
                select(InfoQuestion)
                .where(InfoQuestion.is_active.is_(True))
                .order_by(InfoQuestion.sort_order, InfoQuestion.question)
            )
        )
