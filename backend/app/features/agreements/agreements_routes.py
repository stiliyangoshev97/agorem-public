"""Agreements endpoints (the token-addressed sign flow + owner-only PDF).

Viewing by token is public (the recipient reads before signing in); the Sign action requires a verified
session whose email == recipient_email (else 403). The PDF download is owner-scoped (404 if not owner).
There is deliberately NO client-facing issue/void route: issuing/voiding is an operator action handled by
the shared agreement_service. The in-dashboard operator surface is not built yet (an operator issues via
scripts/issue_agreement.py for now); when it lands it will delegate to the same service.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, Response

from app.core.dependencies import get_current_user
from app.core.maintenance import require_app_available
from app.core.rate_limit import RATE_LIMIT_DEFAULT, RATE_LIMIT_SIGN, limiter
from app.db.models.user import User
from app.features.agreements.agreements_controller import AgreementsController
from app.features.agreements.agreements_dependencies import get_agreements_controller
from app.features.agreements.agreements_schemas import AgreementView, SignRequest, SignResponse

router = APIRouter(prefix="/api/agreements", tags=["agreements"])


@router.get("/sign/{token}", response_model=AgreementView)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def view_agreement(
    request: Request,
    token: str,
    controller: AgreementsController = Depends(get_agreements_controller),
) -> AgreementView:
    return await controller.view(token=token)


@router.get("/sign/{token}/pdf", response_class=Response)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def view_source_pdf(
    request: Request,
    token: str,
    controller: AgreementsController = Depends(get_agreements_controller),
) -> Response:
    """The counterparty reads an uploaded PDF before signing (bearer credential = the token)."""
    pdf_bytes = await controller.source_pdf(token=token)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="agreement.pdf"'},
    )


@router.post("/sign/{token}", response_model=SignResponse)
@limiter.limit(RATE_LIMIT_SIGN)
async def sign_agreement(
    request: Request,
    token: str,
    data: SignRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: AgreementsController = Depends(get_agreements_controller),
) -> SignResponse:
    return await controller.sign(
        token=token,
        user_id=user.id,
        signer_email=user.email,
        signer_name=data.signer_name,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


@router.get("/{agreement_id}/pdf", response_class=Response)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def download_pdf(
    request: Request,
    agreement_id: uuid.UUID,
    user: User = Depends(get_current_user),
    controller: AgreementsController = Depends(get_agreements_controller),
) -> Response:
    pdf_bytes = await controller.pdf(agreement_id=agreement_id, user_id=user.id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="agreement.pdf"'},
    )


@router.get("/{agreement_id}/certificate", response_class=Response)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def download_certificate(
    request: Request,
    agreement_id: uuid.UUID,
    user: User = Depends(get_current_user),
    controller: AgreementsController = Depends(get_agreements_controller),
) -> Response:
    """The standalone Signature record certificate (0.97.0, eIDAS option B); owner-scoped, upload-source only."""
    certificate_bytes = await controller.certificate(agreement_id=agreement_id, user_id=user.id)
    return Response(
        content=certificate_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="signature-record.pdf"'},
    )
