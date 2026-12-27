"""DB access for the pages feature: read the operator-managed site settings (announcement + maintenance)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.app_settings import AppSetting


class PagesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_settings_map(self, keys: Iterable[str]) -> dict[str, Any]:
        rows = await self._session.execute(
            select(AppSetting.key, AppSetting.value).where(AppSetting.key.in_(tuple(keys)))
        )
        return {key: value for key, value in rows.all()}
