"""HTTP mapping for AI Agreements: drive the service, shape responses. No business logic here.

The service raises the typed AppExceptions (402 insufficient credits, 404 cross-user/unknown, 409
conflict, 422 bad input/upload/placement), which the global handler maps to clean JSON.
"""

from __future__ import annotations

import uuid

from fastapi import UploadFile

from app.db.models.user import User
from app.features.agreements.agreements_schemas import SignResponse
from app.features.ai_agreements import ai_agreements_schemas as s
from app.features.ai_agreements.ai_agreements_service import AiAgreementsService


class AiAgreementsController:
    def __init__(self, service: AiAgreementsService) -> None:
        self._service = service

    async def scan(self, *, user: User, file: UploadFile) -> s.ScanResponse:
        return await self._service.scan(user=user, file=file)

    async def list_evaluations(
        self, *, user_id: uuid.UUID, limit: int, offset: int
    ) -> s.EvaluationsListResponse:
        return await self._service.list_evaluations(user_id=user_id, limit=limit, offset=offset)

    async def get_evaluation(self, *, user_id: uuid.UUID, evaluation_id: str) -> s.EvaluationDetailResponse:
        return await self._service.get_evaluation(user_id=user_id, evaluation_id=evaluation_id)

    async def get_source_pdf(self, *, user_id: uuid.UUID, evaluation_id: str) -> bytes:
        return await self._service.get_source_pdf(user_id=user_id, evaluation_id=evaluation_id)

    async def sign(
        self, *, user: User, evaluation_id: str, data: s.SignRequest, ip: str | None, user_agent: str | None
    ) -> SignResponse:
        return await self._service.sign(
            user=user, evaluation_id=evaluation_id, data=data, ip=ip, user_agent=user_agent
        )

    async def send(self, *, user: User, agreement_id: uuid.UUID, data: s.SendRequest) -> s.SendResponse:
        return await self._service.send(
            user=user, agreement_id=agreement_id, recipient_emails=list(data.recipient_emails)
        )

    async def list_documents(
        self, *, user_id: uuid.UUID, limit: int, offset: int
    ) -> s.DocumentsListResponse:
        return await self._service.list_documents(user_id=user_id, limit=limit, offset=offset)
