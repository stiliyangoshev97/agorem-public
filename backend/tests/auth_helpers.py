"""Helpers for the auth + agreements trust tier: ASGI clients (anon + bearer-token), user creation,
agreement issue + row readers, and a token-expiry nudge. Mirrors the patterns in scripts/smoke_auth.py and
scripts/smoke_agreements.py."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select, update

from app.core.security import create_session_token
from app.db.models.agreement import Agreement, AgreementSignature
from app.db.models.auth_token import AuthToken
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.agreements.agreements_repository import AgreementsRepository
from app.features.agreements.agreements_service import AgreementsService
from app.main import app

_DEFAULT_BODY = "<h3>Article 1. Scope</h3><p>The Provider builds the software.</p>"


def make_client() -> httpx.AsyncClient:
    """An anonymous ASGI client (no session)."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def authed_client(user_id: uuid.UUID, email: str) -> httpx.AsyncClient:
    """An ASGI client carrying a valid bearer token (Authorization header) for the given user."""
    client = make_client()
    client.headers["Authorization"] = f"Bearer {create_session_token(user_id, email)}"
    return client


async def create_user(*, email: str | None = None, name: str = "Test User") -> tuple[uuid.UUID, str]:
    email = email or f"u-{uuid.uuid4().hex[:10]}@example.com"
    async with async_session_factory() as session:
        user = User(id=uuid.uuid4(), name=name, email=email)
        session.add(user)
        await session.commit()
        return user.id, email


async def expire_login_token(email: str) -> None:
    """Push the active login code's expiry into the past (for the expired-code test)."""
    async with async_session_factory() as session:
        await session.execute(
            update(AuthToken)
            .where(AuthToken.email == email, AuthToken.kind == "login")
            .values(expires_at=datetime.now(tz=timezone.utc) - timedelta(minutes=1))
        )
        await session.commit()


async def issue_agreement(
    recipient_email: str, *, title: str = "Service Agreement Test", body_html: str = _DEFAULT_BODY
) -> tuple[str, str]:
    """Issue via the service (the operator path); return (agreement_id, raw sign token)."""
    async with async_session_factory() as session:
        result = await AgreementsService(AgreementsRepository(session)).issue(
            title=title, body_html=body_html, recipient_email=recipient_email
        )
    token = result.sign_url.split("token=", 1)[1]
    return str(result.id), token


async def void_agreement(agreement_id: str) -> None:
    """Void an issued agreement via the service (for the void-link refusal test)."""
    async with async_session_factory() as session:
        await AgreementsService(AgreementsRepository(session)).void(agreement_id=uuid.UUID(agreement_id))
        await session.commit()


async def agreement_row(agreement_id: str) -> Agreement | None:
    async with async_session_factory() as session:
        return await session.scalar(select(Agreement).where(Agreement.id == uuid.UUID(agreement_id)))


async def signature_row(agreement_id: str) -> AgreementSignature | None:
    async with async_session_factory() as session:
        return await session.scalar(
            select(AgreementSignature).where(AgreementSignature.agreement_id == uuid.UUID(agreement_id))
        )
