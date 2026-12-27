"""Diagnostic endpoints (identity-first): start, answer, verify, wish, report, SSE, fetch.

The interview costs AI on every answer, so start/answer/verify require a signed-in account (the
passwordless auth login carries the email code before the conversation). No anonymous spend.

Start additionally verifies an invisible Cloudflare Turnstile token BEFORE the controller is reached, so a
scripted account never seeds an interview or reaches a Claude call (SPEC: `POST /api/diagnostic
{ turnstile_token }`). The login-code request that minted the account is already Turnstile-gated; this is
the second gate, on the surface where the spending starts."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse

from app.core.dependencies import get_current_user
from app.core.maintenance import require_app_available
from app.core.turnstile import verify_turnstile
from app.core.rate_limit import (
    RATE_LIMIT_AUTH,
    RATE_LIMIT_DEFAULT,
    RATE_LIMIT_DIAGNOSTIC_WISH,
    RATE_LIMIT_LLM,
    RATE_LIMIT_LLM_START,
    limiter,
)
from app.db.models.user import User
from app.features.diagnostic.diagnostic_controller import DiagnosticController
from app.features.diagnostic.diagnostic_dependencies import get_diagnostic_controller
from app.features.diagnostic.diagnostic_schemas import (
    ActiveResponse,
    AnswerRequest,
    AnswerResponse,
    ReportResponse,
    SessionResponse,
    StartDiagnosticRequest,
    StartResponse,
    VerifyResponse,
    WishRequest,
)

router = APIRouter(prefix="/api/diagnostic", tags=["diagnostic"])

# Must equal the frontend's `useTurnstile('diagnostic_start')`: Turnstile binds a token to its action, so
# a token minted for one surface cannot be replayed against another.
_TURNSTILE_ACTION = "diagnostic_start"


def _remote_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ── start (Turnstile before any LLM call) ──
@router.post("", response_model=StartResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_LLM_START)
async def start_diagnostic(
    request: Request,
    data: StartDiagnosticRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: DiagnosticController = Depends(get_diagnostic_controller),
) -> StartResponse:
    await verify_turnstile(data.turnstile_token, action=_TURNSTILE_ACTION, remoteip=_remote_ip(request))
    return await controller.start(data, identity=user)


@router.post("/{session_id}/answer", response_model=AnswerResponse)
@limiter.limit(RATE_LIMIT_LLM)
async def answer_diagnostic(
    request: Request,
    session_id: uuid.UUID,
    data: AnswerRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: DiagnosticController = Depends(get_diagnostic_controller),
) -> AnswerResponse:
    return await controller.answer(session_id, data.answer, identity=user)


@router.post("/{session_id}/verify", response_model=VerifyResponse)
@limiter.limit(RATE_LIMIT_AUTH)
async def verify_diagnostic(
    request: Request,
    session_id: uuid.UUID,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: DiagnosticController = Depends(get_diagnostic_controller),
) -> VerifyResponse:
    return await controller.verify(session_id, identity=user)


@router.post("/{session_id}/wish", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(RATE_LIMIT_DIAGNOSTIC_WISH)
async def submit_wish(
    request: Request,
    session_id: uuid.UUID,
    data: WishRequest,
    response: Response,
    user: User = Depends(get_current_user),
    controller: DiagnosticController = Depends(get_diagnostic_controller),
) -> Response:
    await controller.wish(session_id, data.wish, identity=user)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/{session_id}/report", response_model=ReportResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_report(
    request: Request,
    session_id: uuid.UUID,
    controller: DiagnosticController = Depends(get_diagnostic_controller),
) -> ReportResponse:
    return await controller.get_report(session_id)


@router.get("/{session_id}/events")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def stream_events(
    request: Request,
    session_id: uuid.UUID,
    controller: DiagnosticController = Depends(get_diagnostic_controller),
) -> StreamingResponse:
    return await controller.events(session_id)


# Declared BEFORE GET /{session_id} so "active" is matched here, not parsed as a session UUID.
@router.get("/active", response_model=ActiveResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_active(
    request: Request,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: DiagnosticController = Depends(get_diagnostic_controller),
) -> ActiveResponse:
    return await controller.active(identity=user)


@router.get("/{session_id}", response_model=SessionResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_session(
    request: Request,
    session_id: uuid.UUID,
    controller: DiagnosticController = Depends(get_diagnostic_controller),
) -> SessionResponse:
    return await controller.get(session_id)
