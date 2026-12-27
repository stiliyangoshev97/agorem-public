"""Operator-only reversals (refund/adjust), the no-auto-refund principle, the free taste, and the
subscribe-first top-up gate."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.core.exceptions import ConflictException, NotFoundException, ValidationException
from app.db.models.credit import CreditTransaction, Wallet
from app.db.session import async_session_factory
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from tests.credits_helpers import balance, do_spend, grant, set_subscription_status
from tests.stripe_helpers import checkout_event, post_webhook


async def _topup_tx_id(user_id: uuid.UUID) -> uuid.UUID:
    async with async_session_factory() as session:
        wlt = await session.scalar(select(Wallet).where(Wallet.user_id == user_id))
        tx = await session.scalar(
            select(CreditTransaction).where(
                CreditTransaction.wallet_id == wlt.id, CreditTransaction.kind == "topup"
            )
        )
        return tx.id


async def test_refund_reverses_topup_caps_and_leaves_original(client, make_user):
    user_id = await make_user()
    await post_webhook(
        client, checkout_event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=f"pi_{uuid.uuid4().hex}")[0]
    )
    topup_id = await _topup_tx_id(user_id)

    async with async_session_factory() as session:
        reversal = await CreditsService(CreditsRepository(session)).refund(topup_id, reason="test")
        await session.commit()
    assert reversal.credits_delta == -500
    assert reversal.reverses_transaction_id == topup_id
    assert reversal.amount_cents == -500
    assert await balance(user_id) == 0

    async with async_session_factory() as session:
        original = await session.scalar(select(CreditTransaction).where(CreditTransaction.id == topup_id))
    assert original.credits_delta == 500 and original.kind == "topup"  # untouched

    # a second refund of the fully-refunded top-up is rejected (cumulative cap)
    async with async_session_factory() as session:
        with pytest.raises(ValidationException):
            await CreditsService(CreditsRepository(session)).refund(topup_id, reason="double")


async def test_no_auto_refund_a_spend_cannot_be_reversed(make_user):
    """Drain-protection (0.97.0): refund() reverses TOP-UPS only; a charged spend has no refund path."""
    user_id = await make_user()
    await grant(user_id, 100)
    spend_tx = await do_spend(user_id, 40)
    async with async_session_factory() as session:
        with pytest.raises(NotFoundException):
            await CreditsService(CreditsRepository(session)).refund(spend_tx.id)
    assert await balance(user_id) == 60  # the charge stands; nothing is credited back


async def test_free_taste_granted_once(make_user):
    user_id = await make_user()
    async with async_session_factory() as session:
        granted = await CreditsService(CreditsRepository(session)).ensure_free_pass(user_id)
        await session.commit()
    assert granted == 80
    assert await balance(user_id) == 80

    async with async_session_factory() as session:
        again = await CreditsService(CreditsRepository(session)).ensure_free_pass(user_id)
        await session.commit()
    assert again == 0  # once per account
    assert await balance(user_id) == 80


async def test_create_topup_requires_active_subscription_then_validates(make_user):
    user_id = await make_user()
    # subscribe-first: no active subscription -> blocked before any Stripe call
    async with async_session_factory() as session:
        with pytest.raises(ConflictException):
            await CreditsService(CreditsRepository(session)).create_topup(user_id, pack_id="p5")

    await set_subscription_status(user_id, "active")
    # with the gate passed, the input-validation rules are reachable (all raise before Stripe is called)
    async with async_session_factory() as session:
        service = CreditsService(CreditsRepository(session))
        with pytest.raises(ValidationException):
            await service.create_topup(user_id)  # neither pack nor amount
        with pytest.raises(ValidationException):
            await service.create_topup(user_id, pack_id="p5", amount_cents=500)  # both
        with pytest.raises(ValidationException):
            await service.create_topup(user_id, amount_cents=1)  # below the minimum
