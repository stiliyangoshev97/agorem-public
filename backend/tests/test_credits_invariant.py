"""The load-bearing ledger invariant under mixed operations:
`SUM(credit_transactions.credits_delta) == allowance_credits + credits_balance`, both buckets >= 0,
after EVERY operation, including a seeded-random fuzz of top-ups / spends / refunds / resets / grants.
"""

from __future__ import annotations

import random
import uuid

from sqlalchemy import select

from app.core.exceptions import PaymentException
from app.db.models.credit import CreditTransaction, Wallet
from app.db.session import async_session_factory
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from tests.credits_helpers import balance, do_spend, grant, reconciles, subscribe_via_webhook
from tests.stripe_helpers import checkout_event, invoice_paid_event, post_webhook

_FIXED_FUTURE_PERIOD_END = 1_893_456_000  # 2030-01-01, so resets are deterministic


async def _assert_invariant(user_id: uuid.UUID) -> None:
    async with async_session_factory() as session:
        wlt = await session.scalar(select(Wallet).where(Wallet.user_id == user_id))
        total = await CreditsRepository(session).sum_credits_delta(wlt.id)
        assert total == wlt.allowance_credits + wlt.credits_balance, (
            f"ledger {total} != buckets {wlt.allowance_credits}+{wlt.credits_balance}"
        )
        assert wlt.allowance_credits >= 0 and wlt.credits_balance >= 0


async def _latest_topup_id(user_id: uuid.UUID, payment_intent: str) -> uuid.UUID | None:
    async with async_session_factory() as session:
        wlt = await session.scalar(select(Wallet).where(Wallet.user_id == user_id))
        row = await session.scalar(
            select(CreditTransaction).where(
                CreditTransaction.wallet_id == wlt.id,
                CreditTransaction.kind == "topup",
                CreditTransaction.stripe_payment_intent_id == payment_intent,
            )
        )
        return row.id if row else None


async def test_invariant_under_seeded_fuzz(client, make_user):
    rng = random.Random(20260630)  # deterministic, reproducible
    user_id = await make_user()
    sid = await subscribe_via_webhook(client, user_id)  # active -> spends are not frozen
    await _assert_invariant(user_id)

    refundable: list[uuid.UUID] = []
    for _ in range(60):
        op = rng.choice(["topup", "spend", "refund", "reset", "grant"])

        if op == "topup":
            pi = f"pi_{uuid.uuid4().hex}"
            payload, _ = checkout_event(user_id=user_id, amount_total=300, credits=300, payment_intent=pi)
            await post_webhook(client, payload)
            tid = await _latest_topup_id(user_id, pi)
            if tid is not None:
                refundable.append(tid)

        elif op == "spend":
            spendable = await balance(user_id)
            if spendable > 0:
                try:
                    await do_spend(user_id, rng.randint(1, spendable))
                except PaymentException:
                    pass

        elif op == "refund" and refundable:
            tid = refundable.pop()
            async with async_session_factory() as session:
                try:
                    await CreditsService(CreditsRepository(session)).refund(tid)
                    await session.commit()
                except Exception:  # noqa: BLE001 — a refund can floor-breach if those credits were spent
                    pass

        elif op == "reset":
            payload, _ = invoice_paid_event(subscription_id=sid, period_end=_FIXED_FUTURE_PERIOD_END)
            await post_webhook(client, payload)

        elif op == "grant":
            await grant(user_id, rng.randint(1, 50))

        await _assert_invariant(user_id)

    assert await reconciles(user_id)
