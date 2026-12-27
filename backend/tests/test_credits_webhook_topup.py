"""Top-up webhook: signature, double-idempotency (event-id + payment-intent), and amount assertion."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.db.models.credit import CreditTransaction, Wallet
from app.db.session import async_session_factory
from tests.credits_helpers import balance, reconciles, topup_count
from tests.stripe_helpers import checkout_event, post_webhook


async def test_signed_topup_credits_once(client, make_user):
    user_id = await make_user()
    pi = f"pi_{uuid.uuid4().hex}"
    payload, eid = checkout_event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=pi)
    response = await post_webhook(client, payload)
    assert response.status_code == 200, response.text
    assert await balance(user_id) == 500
    assert await topup_count(user_id) == 1

    async with async_session_factory() as session:
        wlt = await session.scalar(select(Wallet).where(Wallet.user_id == user_id))
        tx = await session.scalar(
            select(CreditTransaction).where(
                CreditTransaction.wallet_id == wlt.id, CreditTransaction.kind == "topup"
            )
        )
    assert tx.credits_delta == 500
    assert tx.amount_cents == 500
    assert tx.balance_after_credits == 500
    assert tx.stripe_payment_intent_id == pi
    assert tx.stripe_event_id == eid


async def test_duplicate_event_id_is_noop(client, make_user):
    user_id = await make_user()
    payload, _ = checkout_event(
        user_id=user_id, pack_id="p5", amount_total=500, payment_intent=f"pi_{uuid.uuid4().hex}"
    )
    assert (await post_webhook(client, payload)).status_code == 200
    assert (await post_webhook(client, payload)).status_code == 200  # same event.id resent
    assert await balance(user_id) == 500
    assert await topup_count(user_id) == 1


async def test_same_payment_intent_new_event_is_noop(client, make_user):
    user_id = await make_user()
    pi = f"pi_{uuid.uuid4().hex}"
    first, _ = checkout_event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=pi)
    second, _ = checkout_event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=pi)
    await post_webhook(client, first)
    assert (await post_webhook(client, second)).status_code == 200
    assert await balance(user_id) == 500
    assert await topup_count(user_id) == 1


async def test_distinct_payments_credit_again(client, make_user):
    user_id = await make_user()
    for _ in range(2):
        payload, _ = checkout_event(
            user_id=user_id, pack_id="p5", amount_total=500, payment_intent=f"pi_{uuid.uuid4().hex}"
        )
        await post_webhook(client, payload)
    assert await balance(user_id) == 1000
    assert await topup_count(user_id) == 2


async def test_bad_signature_rejected_no_credit(client, make_user):
    user_id = await make_user()
    payload, _ = checkout_event(
        user_id=user_id, pack_id="p5", amount_total=500, payment_intent=f"pi_{uuid.uuid4().hex}"
    )
    response = await post_webhook(client, payload, valid_signature=False)
    assert response.status_code == 400
    assert await balance(user_id) == 0


async def test_unpaid_and_no_metadata_no_credit(client, make_user):
    user_id = await make_user()
    unpaid, _ = checkout_event(
        user_id=user_id, pack_id="p5", amount_total=500,
        payment_intent=f"pi_{uuid.uuid4().hex}", payment_status="unpaid",
    )
    response = await post_webhook(client, unpaid)
    assert response.status_code == 200 and await balance(user_id) == 0

    no_meta, _ = checkout_event(
        user_id=user_id, pack_id="p5", amount_total=500,
        payment_intent=f"pi_{uuid.uuid4().hex}", with_metadata=False,
    )
    response = await post_webhook(client, no_meta)
    assert response.status_code == 200 and await balance(user_id) == 0


async def test_amount_mismatch_refused(client, make_user):
    user_id = await make_user()
    mismatch, _ = checkout_event(
        user_id=user_id, pack_id="p5", amount_total=99, payment_intent=f"pi_{uuid.uuid4().hex}"
    )
    response = await post_webhook(client, mismatch)
    assert response.status_code == 200 and await balance(user_id) == 0


async def test_custom_amount_topup_and_mismatch(client, make_user):
    user_id = await make_user()
    good, _ = checkout_event(
        user_id=user_id, amount_total=10_000, credits=10_000, payment_intent=f"pi_{uuid.uuid4().hex}"
    )
    response = await post_webhook(client, good)
    assert response.status_code == 200 and await balance(user_id) == 10_000

    # paid amount != the frozen metadata.amount_cents -> refuse to credit
    bad, _ = checkout_event(
        user_id=user_id, amount_total=10_000, credits=10_000,
        amount_cents_meta=9_999, payment_intent=f"pi_{uuid.uuid4().hex}",
    )
    response = await post_webhook(client, bad)
    assert response.status_code == 200 and await balance(user_id) == 10_000
    assert await reconciles(user_id)
