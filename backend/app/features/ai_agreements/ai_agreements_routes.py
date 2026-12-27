"""AI Agreements endpoints: Scan (paid, Turnstile-before-LLM) then Sign (free, a real placed signature),
then download (the shared executed-copy route) or send. All reads are ownership-scoped (cross-user -> 404).

Route ordering: the static `/evaluations` and `/documents` collection paths are declared before the
`/{id}` variants so a collection request is never captured as an id.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile

from app.core.dependencies import get_current_user
from app.core.maintenance import require_app_available
from app.core.rate_limit import (
    RATE_LIMIT_AGREEMENT_ACTION,
    RATE_LIMIT_AGREEMENT_SEND_DAILY,
    RATE_LIMIT_DEFAULT,
    RATE_LIMIT_SIGN,
    limiter,
)
from app.core.turnstile import verify_turnstile
from app.db.models.user import User
from app.features.agreements.agreements_schemas import SignResponse
from app.features.ai_agreements.ai_agreements_controller import AiAgreementsController
from app.features.ai_agreements.ai_agreements_dependencies import get_ai_agreements_controller
from app.features.ai_agreements.ai_agreements_schemas import (
    DocumentsListResponse,
    EvaluationDetailResponse,
    EvaluationsListResponse,
    ScanResponse,
    SendRequest,
    SendResponse,
    SignRequest,
)

router = APIRouter(prefix="/api/understand-and-sign", tags=["understand-and-sign"])

_TURNSTILE_ACTION = "ai_agreements"


def _remote_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ── step 1: scan (paid; Turnstile before any LLM call) ──
@router.post("/scan", response_model=ScanResponse)
@limiter.limit(RATE_LIMIT_AGREEMENT_ACTION)
async def scan(
    request: Request,
    file: UploadFile = File(...),
    turnstile_token: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: AiAgreementsController = Depends(get_ai_agreements_controller),
) -> ScanResponse:
    await verify_turnstile(turnstile_token, action=_TURNSTILE_ACTION, remoteip=_remote_ip(request))
    return await controller.scan(user=user, file=file)


@router.get("/evaluations", response_model=EvaluationsListResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_evaluations(
    request: Request,
    limit: int = Query(default=5, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    controller: AiAgreementsController = Depends(get_ai_agreements_controller),
) -> EvaluationsListResponse:
    return await controller.list_evaluations(user_id=user.id, limit=limit, offset=offset)


@router.get("/documents", response_model=DocumentsListResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_documents(
    request: Request,
    limit: int = Query(default=5, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    controller: AiAgreementsController = Depends(get_ai_agreements_controller),
) -> DocumentsListResponse:
    return await controller.list_documents(user_id=user.id, limit=limit, offset=offset)


@router.get("/evaluations/{evaluation_id}", response_model=EvaluationDetailResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_evaluation(
    request: Request,
    evaluation_id: str,
    user: User = Depends(get_current_user),
    controller: AiAgreementsController = Depends(get_ai_agreements_controller),
) -> EvaluationDetailResponse:
    return await controller.get_evaluation(user_id=user.id, evaluation_id=evaluation_id)


@router.get("/evaluations/{evaluation_id}/pdf", response_class=Response)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_source_pdf(
    request: Request,
    evaluation_id: str,
    user: User = Depends(get_current_user),
    controller: AiAgreementsController = Depends(get_ai_agreements_controller),
) -> Response:
    pdf_bytes = await controller.get_source_pdf(user_id=user.id, evaluation_id=evaluation_id)
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": "inline"})


# ── step 2: sign (free; the owner places his signature on the document) ──
@router.post("/evaluations/{evaluation_id}/sign", response_model=SignResponse)
@limiter.limit(RATE_LIMIT_SIGN)
async def sign(
    request: Request,
    evaluation_id: str,
    data: SignRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: AiAgreementsController = Depends(get_ai_agreements_controller),
) -> SignResponse:
    return await controller.sign(
        user=user,
        evaluation_id=evaluation_id,
        data=data,
        ip=_remote_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


# ── send the executed copy to recipients (free; plain delivery) ──
@router.post("/agreements/{agreement_id}/send", response_model=SendResponse)
@limiter.limit(RATE_LIMIT_AGREEMENT_SEND_DAILY)  # per-user daily cap: bounds outbound email fan-out
@limiter.limit(RATE_LIMIT_AGREEMENT_ACTION)
async def send(
    request: Request,
    agreement_id: uuid.UUID,
    data: SendRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: AiAgreementsController = Depends(get_ai_agreements_controller),
) -> SendResponse:
    return await controller.send(user=user, agreement_id=agreement_id, data=data)
