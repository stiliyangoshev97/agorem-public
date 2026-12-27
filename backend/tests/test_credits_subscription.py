"""Subscription lifecycle through the webhook: subscribe -> allowance reset -> dunning -> cancel."""

from __future__ import annotations

import time
import uuid

from tests.credits_helpers import do_spend, reconciles, subscription, txs_by_kind, wallet
from tests.stripe_helpers import (
    checkout_event,
    invoice_paid_event,
    invoice_payment_failed_event,
    post_webhook,
    sub_checkout_event,
    sub_deleted_event,
)


async def test_subscribe_sets_allowance(client, make_user):
    user_id = await make_user()
    payload, _ = sub_checkout_event(user_id=user_id, subscription_id=f"sub_{uuid.uuid4().hex}")
    assert (await post_webhook(client, payload)).status_code == 200

    wlt = await wallet(user_id)
    assert wlt.allowance_credits > 0
    sub = await subscription(user_id)
    assert sub is not None and sub.status == "active"
    started = await txs_by_kind(user_id, "subscription_started")
    assert len(started) == 1 and started[0].interval == "monthly"


async def test_invoice_paid_resets_allowance_idempotently(client, make_user):
    user_id = await make_user()
    sid = f"sub_{uuid.uuid4().hex}"
    await post_webhook(client, sub_checkout_event(user_id=user_id, subscription_id=sid)[0])
    allowance = (await wallet(user_id)).allowance_credits

    await do_spend(user_id, 50)
    assert (await wallet(user_id)).allowance_credits == allowance - 50

    invoice, _ = invoice_paid_event(subscription_id=sid, period_end=int(time.time()) + 30 * 86400)
    assert (await post_webhook(client, invoice)).status_code == 200
    assert (await wallet(user_id)).allowance_credits == allowance  # reset (set, not add)

    assert (await post_webhook(client, invoice)).status_code == 200  # duplicate event id
    assert (await wallet(user_id)).allowance_credits == allowance
    renewed = await txs_by_kind(user_id, "subscription_renewed")
    assert len(renewed) == 1 and renewed[0].interval == "monthly" and renewed[0].amount_cents == 999


async def test_dunning_marks_past_due_one_row_per_invoice(client, make_user):
    user_id = await make_user()
    sid = f"sub_{uuid.uuid4().hex}"
    await post_webhook(client, sub_checkout_event(user_id=user_id, subscription_id=sid)[0])

    invoice_id = f"in_{uuid.uuid4().hex}"
    for _ in range(2):  # Stripe retries dunning on the SAME invoice
        await post_webhook(client, invoice_payment_failed_event(subscription_id=sid, invoice_id=invoice_id)[0])

    failed = await txs_by_kind(user_id, "subscription_payment_failed")
    assert len(failed) == 1 and failed[0].credits_delta == 0
    assert (await subscription(user_id)).status == "past_due"


async def test_cancel_keeps_purchased_and_writes_one_row(client, make_user):
    user_id = await make_user()
    sid = f"sub_{uuid.uuid4().hex}"
    await post_webhook(client, sub_checkout_event(user_id=user_id, subscription_id=sid)[0])
    await post_webhook(
        client, checkout_event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=f"pi_{uuid.uuid4().hex}")[0]
    )
    assert (await wallet(user_id)).credits_balance == 500

    cancel, _ = sub_deleted_event(subscription_id=sid, period_end=int(time.time()) + 86400)
    assert (await post_webhook(client, cancel)).status_code == 200
    assert (await subscription(user_id)).status == "canceled"
    assert (await wallet(user_id)).credits_balance == 500  # purchased survive cancellation

    canceled = await txs_by_kind(user_id, "subscription_canceled")
    assert len(canceled) == 1 and canceled[0].credits_delta == 0 and canceled[0].interval == "monthly"
    assert await reconciles(user_id)  # the zero-credit lifecycle rows keep the invariant
