"""DI chain for AI Agreements: session -> repositories -> services -> controller.

The shared AgreementsService is constructed on the same request session (one engine, one model), and
CreditsService is injected for the charge/settle path. All repositories share the one request session.
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.agreements.agreements_repository import AgreementsRepository
from app.features.agreements.agreements_service import AgreementsService
from app.features.ai_agreements.ai_agreements_controller import AiAgreementsController
from app.features.ai_agreements.ai_agreements_repository import AiAgreementsRepository
from app.features.ai_agreements.ai_agreements_service import AiAgreementsService
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService


def get_ai_agreements_controller(
    session: AsyncSession = Depends(get_async_session),
) -> AiAgreementsController:
    service = AiAgreementsService(
        AiAgreementsRepository(session),
        credits=CreditsService(CreditsRepository(session)),
        agreements=AgreementsService(AgreementsRepository(session)),
    )
    return AiAgreementsController(service)
