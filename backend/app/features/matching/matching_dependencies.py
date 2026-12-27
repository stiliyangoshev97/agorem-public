"""DI chain for Matching: session -> repository -> service -> controller."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.matching.matching_controller import MatchingController
from app.features.matching.matching_repository import MatchingRepository
from app.features.matching.matching_service import MatchingService


def get_matching_service(session: AsyncSession = Depends(get_async_session)) -> MatchingService:
    return MatchingService(MatchingRepository(session))


def get_matching_controller(
    service: MatchingService = Depends(get_matching_service),
) -> MatchingController:
    return MatchingController(service)
