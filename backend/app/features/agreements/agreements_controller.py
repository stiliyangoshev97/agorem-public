"""HTTP mapping for Agreements: drive the service, shape responses. No business logic here.

The service raises the typed AppExceptions (NotFoundException 404 for an invalid token / non-owned PDF,
ForbiddenException 403 for the signer-email mismatch, ConflictException 409 for an unsignable state),
which the global handler maps to clean JSON.
"""

from __future__ import annotations

import uuid

from app.features.agreements.agreements_schemas import (
    AgreementsListResponse,
    AgreementView,
    SignResponse,
)
from app.features.agreements.agreements_service import AgreementsService


class AgreementsController:
    def __init__(self, service: AgreementsService) -> None:
        self._service = service

    async def view(self, *, token: str) -> AgreementView:
        return await self._service.view(token=token)

    async def source_pdf(self, *, token: str) -> bytes:
        return await self._service.render_source_pdf_for_token(token=token)

    async def sign(
        self,
        *,
        token: str,
        user_id: uuid.UUID,
        signer_email: str,
        signer_name: str,
        ip: str | None,
        user_agent: str | None,
    ) -> SignResponse:
        return await self._service.sign(
            token=token,
            user_id=user_id,
            signer_email=signer_email,
            signer_name=signer_name,
            ip=ip,
            user_agent=user_agent,
        )

    async def account_list(self, *, user_id: uuid.UUID) -> AgreementsListResponse:
        agreements = await self._service.list_for_user(user_id=user_id)
        return AgreementsListResponse(agreements=agreements)

    async def pdf(self, *, agreement_id: uuid.UUID, user_id: uuid.UUID) -> bytes:
        return await self._service.render_pdf_for_user(agreement_id=agreement_id, user_id=user_id)

    async def certificate(self, *, agreement_id: uuid.UUID, user_id: uuid.UUID) -> bytes:
        return await self._service.render_certificate_pdf_for_user(agreement_id=agreement_id, user_id=user_id)
