"""Info business logic: the open, no-email clickable Q&A."""

from __future__ import annotations

from app.db.models.info import InfoQuestion
from app.features.info.info_repository import InfoRepository


class InfoService:
    def __init__(self, repository: InfoRepository) -> None:
        self._repo = repository

    async def list_questions(self) -> list[InfoQuestion]:
        return await self._repo.list_active_questions()
