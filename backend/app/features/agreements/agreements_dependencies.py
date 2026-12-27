"""DI chain for Agreements: session -> repository -> service -> controller."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.agreements.agreements_controller import AgreementsController
from app.features.agreements.agreements_repository import AgreementsRepository
from app.features.agreements.agreements_service import AgreementsService


def get_agreements_controller(
    session: AsyncSession = Depends(get_async_session),
) -> AgreementsController:
    return AgreementsController(AgreementsService(AgreementsRepository(session)))
