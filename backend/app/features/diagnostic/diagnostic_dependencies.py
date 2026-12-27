"""DI chain for the diagnostic: session → repository → service → controller.

Identity-first (0.70.0): the diagnostic no longer sends its own OTP (the passwordless auth login carries
the code before the interview), so the service no longer depends on the auth service."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.diagnostic.diagnostic_controller import DiagnosticController
from app.features.diagnostic.diagnostic_repository import DiagnosticRepository
from app.features.diagnostic.diagnostic_service import DiagnosticService


def get_diagnostic_controller(session: AsyncSession = Depends(get_async_session)) -> DiagnosticController:
    service = DiagnosticService(DiagnosticRepository(session))
    return DiagnosticController(service)
