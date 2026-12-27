"""HTTP mapping for the Info feature: drive the service, shape the response."""

from __future__ import annotations

from app.features.info.info_schemas import InfoQuestionOut, InfoQuestionsResponse
from app.features.info.info_service import InfoService


class InfoController:
    def __init__(self, service: InfoService) -> None:
        self._service = service

    async def questions(self) -> InfoQuestionsResponse:
        items = await self._service.list_questions()
        return InfoQuestionsResponse(questions=[InfoQuestionOut.model_validate(q) for q in items])
