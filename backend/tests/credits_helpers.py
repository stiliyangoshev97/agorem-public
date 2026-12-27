"""Shared read + setup helpers for the credits tests. Each opens its own short session (post-commit reads),
mirroring how the account/wallet endpoints read after a request boundary commits."""

from __future__ import annotations

import uuid

import httpx
from sqlalchemy import select

from app.db.models.credit import CreditTransaction, Subscription, Wallet
from app.db.session import async_session_factory
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from tests.stripe_helpers import post_webhook, sub_checkout_event


async def balance(user_id: uuid.UUID) -> int:
    async with async_session_factory() as session:
        return await CreditsService(CreditsRepository(session)).get_balance(user_id)


async def wallet(user_id: uuid.UUID) -> Wallet | None:
    async with async_session_factory() as session:
        return await session.scalar(select(Wallet).where(Wallet.user_id == user_id))


async def subscription(user_id: uuid.UUID) -> Subscription | None:
    async with async_session_factory() as session:
        return await session.scalar(select(Subscription).where(Subscription.user_id == user_id))


async def txs_by_kind(user_id: uuid.UUID, kind: str) -> list[CreditTransaction]:
    async with async_session_factory() as session:
        wlt = await session.scalar(select(Wallet).where(Wallet.user_id == user_id))
        if wlt is None:
            return []
        rows = await session.scalars(
            select(CreditTransaction)
            .where(CreditTransaction.wallet_id == wlt.id, CreditTransaction.kind == kind)
            .order_by(CreditTransaction.created_at)
        )
        return list(rows)


async def topup_count(user_id: uuid.UUID) -> int:
    return len(await txs_by_kind(user_id, "topup"))


async def reconciles(user_id: uuid.UUID) -> bool:
    async with async_session_factory() as session:
        wlt = await session.scalar(select(Wallet).where(Wallet.user_id == user_id))
        return await CreditsService(CreditsRepository(session)).reconcile(wlt.id)


async def grant(user_id: uuid.UUID, credits: int, *, key: str | None = None) -> CreditTransaction:
    """Seed purchased credits via the operator adjustment primitive (keeps the ledger reconciled)."""
    async with async_session_factory() as session:
        tx = await CreditsService(CreditsRepository(session)).adjust(
            user_id, credits=credits, description="test seed", idempotency_key=key
        )
        await session.commit()
        return tx


async def do_spend(user_id: uuid.UUID, credits: int, *, key: str | None = None, slug: str | None = None) -> CreditTransaction:
    async with async_session_factory() as session:
        tx = await CreditsService(CreditsRepository(session)).spend(
            user_id,
            credits=credits,
            product_run_id=uuid.uuid4(),
            idempotency_key=key or f"run_{uuid.uuid4().hex}",
            product_slug=slug,
        )
        await session.commit()
        return tx


async def set_subscription_status(user_id: uuid.UUID, status: str, *, interval: str = "monthly") -> None:
    """Insert/replace a subscription row at a given status (for the Model C freeze tests)."""
    async with async_session_factory() as session:
        existing = await session.scalar(select(Subscription).where(Subscription.user_id == user_id))
        if existing is None:
            session.add(
                Subscription(
                    id=uuid.uuid4(), user_id=user_id, status=status, interval=interval,
                    stripe_subscription_id=f"sub_{uuid.uuid4().hex}", plan_credits=1200, price_cents=999,
                )
            )
        else:
            existing.status = status
        await session.commit()


async def subscribe_via_webhook(client: httpx.AsyncClient, user_id: uuid.UUID, *, subscription_id: str | None = None) -> str:
    """Activate a subscription through the real webhook (sets the allowance via subscription_started)."""
    sid = subscription_id or f"sub_{uuid.uuid4().hex}"
    payload, _ = sub_checkout_event(user_id=user_id, subscription_id=sid)
    response = await post_webhook(client, payload)
    assert response.status_code == 200, response.text
    return sid
