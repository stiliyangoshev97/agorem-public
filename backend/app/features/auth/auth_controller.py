"""HTTP mapping for auth: drive the service, issue the session token, map errors to AppException."""

from __future__ import annotations

from app.core.exceptions import ValidationException
from app.core.security import create_session_token
from app.core.turnstile import verify_turnstile
from app.features.auth.auth_schemas import (
    LoginVerifyResponse,
    UserResponse,
)
from app.features.auth.auth_service import AuthService, InvalidCredentials

_GENERIC_INVALID = "That code is invalid or has expired. Request a new one."


class AuthController:
    def __init__(self, service: AuthService) -> None:
        self._service = service

    async def request_login_code(
        self, *, email: str, turnstile_token: str | None = None, remoteip: str | None = None
    ) -> None:
        # Gate the code email BEFORE issuing (action login_request). Bypasses in dev, fails closed in prod.
        await verify_turnstile(turnstile_token, action="login_request", remoteip=remoteip)
        await self._service.request_login_code(email=email)

    async def verify_login_code(
        self,
        *,
        email: str,
        code: str,
        name: str | None,
        terms_accepted: bool = False,
        marketing_opt_in: bool = False,
    ) -> LoginVerifyResponse:
        try:
            user, needs_name = await self._service.verify_login_code(
                email=email,
                code=code,
                name=name,
                terms_accepted=terms_accepted,
                marketing_opt_in=marketing_opt_in,
            )
        except InvalidCredentials:
            raise ValidationException(_GENERIC_INVALID)
        if needs_name or user is None:
            return LoginVerifyResponse(needs_name=True, user=None)
        return LoginVerifyResponse(
            needs_name=False,
            user=UserResponse.model_validate(user),
            token=create_session_token(user.id, user.email),
        )
