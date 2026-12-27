"""Typed application exceptions + FastAPI handlers that map them to clean JSON (no internals leak)."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class AppException(Exception):
    """Base for all domain errors. Controllers raise these; routes never catch."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, detail: str | None = None, *, code: str | None = None) -> None:
        self.detail = detail or self.code
        if code:
            self.code = code
        super().__init__(self.detail)


class BadRequestException(AppException):
    status_code = 400
    code = "bad_request"


class ValidationException(AppException):
    status_code = 422
    code = "validation_error"


class UnauthorizedException(AppException):
    status_code = 401
    code = "unauthorized"


class NotAuthenticatedException(UnauthorizedException):
    code = "not_authenticated"


class ForbiddenException(AppException):
    status_code = 403
    code = "forbidden"


class NotFoundException(AppException):
    status_code = 404
    code = "not_found"


class ConflictException(AppException):
    status_code = 409
    code = "conflict"


class PaymentException(AppException):
    status_code = 402
    code = "payment_error"


class RateLimitException(AppException):
    status_code = 429
    code = "rate_limited"


def register_exception_handlers(app: FastAPI) -> None:
    """Wire global handlers: AppException → its status; a schema rejection → one calm line; anything else →
    opaque 500."""

    @app.exception_handler(AppException)
    async def _app_exception_handler(_: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.code, "detail": exc.detail},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default body is a list of Pydantic errors, and the SPA renders the first `msg` verbatim.
        # That put "List should have at most 20 items after validation, not 27" in front of a signer: an
        # internals leak, off-voice, and useless to the person reading it. The schema layer is a backstop, so
        # a request that reaches it has already escaped the UI's own limits; say so plainly once and keep the
        # field paths server-side. A service that wants to explain a specific limit raises ValidationException
        # with its own message and code.
        logger.info("Request rejected by schema at %s: %s", request.url.path, exc.errors())
        return JSONResponse(
            status_code=422,
            content={"error": "invalid_request", "detail": "We could not accept that. Please check and try again."},
        )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", exc)  # full detail server-side only
        return JSONResponse(
            status_code=500,
            content={"error": "internal_error", "detail": "Something went wrong."},
        )
