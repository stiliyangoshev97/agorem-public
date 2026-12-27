"""spend(): allowance-first draw, idempotency, the 0 floor, and the Model C freeze/unfreeze."""

from __future__ import annotations

import uuid

import pytest

from app.core.exceptions import PaymentException, ValidationException
from tests.credits_helpers import (
    balance,
    do_spend,
    grant,
    reconciles,
    set_subscription_status,
    subscribe_via_webhook,
    wallet,
)


async def test_spend_debits_and_is_idempotent(make_user):
    user_id = await make_user()
    await grant(user_id, 1000)
    key = f"run_{uuid.uuid4().hex}"
    first = await do_spend(user_id, 300, key=key)
    assert first.credits_delta == -300
    assert await balance(user_id) == 700
    # the same key returns the same row, no second debit
    again = await do_spend(user_id, 300, key=key)
    assert again.id == first.id
    assert await balance(user_id) == 700


async def test_overspend_refused_never_negative(make_user):
    user_id = await make_user()
    await grant(user_id, 100)
    with pytest.raises(PaymentException) as exc:
        await do_spend(user_id, 10_000)
    assert exc.value.detail == "insufficient_credits"
    assert await balance(user_id) == 100


async def test_zero_or_negative_spend_rejected(make_user):
    user_id = await make_user()
    await grant(user_id, 50)
    with pytest.raises(ValidationException):
        await do_spend(user_id, 0)
    with pytest.raises(ValidationException):
        await do_spend(user_id, -5)
    assert await balance(user_id) == 50


async def test_allowance_drawn_first_then_purchased(client, make_user):
    user_id = await make_user()
    await grant(user_id, 80)  # purchased = 80 (as the free taste would be)
    await subscribe_via_webhook(client, user_id)  # allowance = plan_credits
    wlt = await wallet(user_id)
    allowance = wlt.allowance_credits
    assert allowance > 0 and wlt.credits_balance == 80

    # a spend below the allowance comes entirely from allowance; purchased untouched
    await do_spend(user_id, 50)
    wlt = await wallet(user_id)
    assert wlt.allowance_credits == allowance - 50
    assert wlt.credits_balance == 80

    # overage: drain the remaining allowance, then dip 30 into purchased
    await do_spend(user_id, (allowance - 50) + 30)
    wlt = await wallet(user_id)
    assert wlt.allowance_credits == 0
    assert wlt.credits_balance == 50
    assert await reconciles(user_id)


async def test_model_c_frozen_then_unfrozen(make_user):
    user_id = await make_user()
    await grant(user_id, 30)
    await set_subscription_status(user_id, "canceled")

    with pytest.raises(PaymentException) as exc:
        await do_spend(user_id, 10)
    assert exc.value.code == "subscription_inactive"
    assert (await wallet(user_id)).credits_balance == 30  # preserved, not spent

    # re-subscribing unfreezes the same credits
    await set_subscription_status(user_id, "active")
    await do_spend(user_id, 10)
    assert (await wallet(user_id)).credits_balance == 20
    assert await reconciles(user_id)
