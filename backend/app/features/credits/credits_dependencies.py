"""DI chain for Credits & Wallet: session -> repository -> service -> controller."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.credits.credits_controller import CreditsController
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService


def get_credits_controller(session: AsyncSession = Depends(get_async_session)) -> CreditsController:
    return CreditsController(CreditsService(CreditsRepository(session)))
