"""DI chain for the Knowledge Assistant: session -> repository -> service (+ CreditsService) -> controller.

All repositories share the one request session; CreditsService is injected for the charge/settle path.
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from app.features.knowledge_assistant.knowledge_assistant_controller import KnowledgeAssistantController
from app.features.knowledge_assistant.knowledge_assistant_repository import KnowledgeAssistantRepository
from app.features.knowledge_assistant.knowledge_assistant_service import KnowledgeAssistantService


def get_knowledge_assistant_controller(
    session: AsyncSession = Depends(get_async_session),
) -> KnowledgeAssistantController:
    service = KnowledgeAssistantService(
        KnowledgeAssistantRepository(session),
        credits=CreditsService(CreditsRepository(session)),
    )
    return KnowledgeAssistantController(service)
