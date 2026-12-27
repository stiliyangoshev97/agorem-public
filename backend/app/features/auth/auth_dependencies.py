"""DI chains for auth + account: session → repository → service → controller."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.auth.account_controller import AccountController
from app.features.auth.account_service import AccountService
from app.features.auth.auth_controller import AuthController
from app.features.auth.auth_repository import AuthRepository
from app.features.auth.auth_service import AuthService


def get_auth_controller(session: AsyncSession = Depends(get_async_session)) -> AuthController:
    return AuthController(AuthService(AuthRepository(session)))


def get_account_controller(session: AsyncSession = Depends(get_async_session)) -> AccountController:
    return AccountController(AccountService(AuthRepository(session)))
