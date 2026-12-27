"""Auth endpoints: passwordless login code. Request endpoints always 204."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from slowapi.util import get_remote_address

from app.core.rate_limit import RATE_LIMIT_AUTH, limiter
from app.features.auth.auth_controller import AuthController
from app.features.auth.auth_dependencies import get_auth_controller
from app.features.auth.auth_schemas import (
    LoginRequest,
    LoginVerify,
    LoginVerifyResponse,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login/request", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(RATE_LIMIT_AUTH)
async def request_login_code(
    request: Request,
    data: LoginRequest,
    response: Response,
    controller: AuthController = Depends(get_auth_controller),
) -> Response:
    """Always 204. 'enter the code we emailed you' whether or not the account already exists."""
    await controller.request_login_code(
        email=data.email,
        turnstile_token=data.turnstile_token,
        remoteip=get_remote_address(request),
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/login/verify", response_model=LoginVerifyResponse)
@limiter.limit(RATE_LIMIT_AUTH)
async def verify_login_code(
    request: Request,
    data: LoginVerify,
    controller: AuthController = Depends(get_auth_controller),
) -> LoginVerifyResponse:
    """Existing account → returns { token, user }; the SPA stores the token. New email → needs_name=true
    (the UI collects a name, then re-verifies the same code)."""
    return await controller.verify_login_code(
        email=data.email,
        code=data.code,
        name=data.name,
        terms_accepted=data.terms_accepted,
        marketing_opt_in=data.marketing_opt_in,
    )
