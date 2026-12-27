"""DI chain for the pages feature: session → repository → service → controller."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.pages.pages_controller import PagesController
from app.features.pages.pages_repository import PagesRepository
from app.features.pages.pages_service import PagesService


def get_controller(session: AsyncSession = Depends(get_async_session)) -> PagesController:
    return PagesController(PagesService(PagesRepository(session)))
