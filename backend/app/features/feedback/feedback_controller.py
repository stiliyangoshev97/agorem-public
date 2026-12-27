"""HTTP mapping for the client feedback channel: thin delegation to the service. No business logic here."""

from __future__ import annotations

import uuid

from app.features.feedback import feedback_schemas as s
from app.features.feedback.feedback_service import FeedbackService


class FeedbackController:
    def __init__(self, service: FeedbackService) -> None:
        self._service = service

    async def submit(
        self, *, user_id: uuid.UUID, data: s.FeedbackCreateRequest
    ) -> s.FeedbackCreateResponse:
        return await self._service.submit(user_id=user_id, data=data)
