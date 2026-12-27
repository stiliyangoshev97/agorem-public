"""DI chain for the Info feature: session → repository → service → controller."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.info.info_controller import InfoController
from app.features.info.info_repository import InfoRepository
from app.features.info.info_service import InfoService


def get_info_controller(session: AsyncSession = Depends(get_async_session)) -> InfoController:
    return InfoController(InfoService(InfoRepository(session)))
