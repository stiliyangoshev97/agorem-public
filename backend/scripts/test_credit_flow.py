"""Deterministic, offline test of the money paths. PASS/FAIL, exits 1 on failure.

No network: a synthetic Stripe `checkout.session.completed` is signed with our test webhook secret and
POSTed via httpx ASGITransport, so we control event.id / metadata / amount_total / payment_intent.
spend + refund + reconcile run through the service directly. These are the operator-side credit primitives:
`refund()` reverses a purchased TOP-UP and `adjust()` is an operator grant; both remain after the
no-auto-refund change (0.97.0). A failed product run no longer credit-backs, so there is no auto-refund
path here to test (the run-engine smokes assert a failed run stays charged).

The load-bearing invariant asserted at the end: SUM(credit_transactions.credits_delta) == credits_balance.

Run from backend/ AFTER `alembic upgrade head`:
    .venv/bin/python -m scripts.test_credit_flow
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import sys
import time
import uuid

import httpx
from sqlalchemy import delete, select

from app.config import get_settings
from app.core.exceptions import ConflictException, PaymentException, ValidationException
from app.core.rate_limit import limiter
from app.db.models.credit import CreditTransaction, StripeEvent, Subscription, Wallet
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.credits.credits_controller import CreditsController
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from app.main import app

_WEBHOOK_SECRET = "whsec_test_credit_flow_secret_value"
_failures: list[str] = []
_event_ids: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}{f' - {detail}' if detail and not condition else ''}")
    if not condition:
        _failures.append(name)


def _sign(payload: bytes) -> str:
    """Build a valid Stripe-Signature header (t=<ts>,v1=<hmac-sha256>) over the RAW payload bytes."""
    ts = int(time.time())
    signed = f"{ts}.".encode() + payload
    sig = hmac.new(_WEBHOOK_SECRET.encode(), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def _event(*, user_id: uuid.UUID, pack_id: str | None = None, amount_total: int, payment_intent: str,
           credits: int | None = None, amount_cents_meta: int | None = None,
           payment_status: str = "paid", event_id: str | None = None,
           event_type: str = "checkout.session.completed", with_metadata: bool = True) -> bytes:
    """A synthetic Checkout session. Pass pack_id for a pack top-up, or credits (+ amount_cents_meta) for a
    custom top-up (the metadata our server would have frozen at checkout creation)."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    _event_ids.append(eid)
    session_obj: dict = {
        "id": f"cs_{uuid.uuid4().hex}",
        "object": "checkout.session",
        "payment_status": payment_status,
        "amount_total": amount_total,
        "payment_intent": payment_intent,
    }
    if with_metadata:
        if credits is not None:
            session_obj["metadata"] = {
                "user_id": str(user_id),
                "credits": str(credits),
                "amount_cents": str(amount_cents_meta if amount_cents_meta is not None else amount_total),
            }
        else:
            session_obj["metadata"] = {"user_id": str(user_id), "pack_id": pack_id}
    return json.dumps({
        "id": eid,
        "object": "event",
        "type": event_type,
        "created": int(time.time()),
        "data": {"object": session_obj},
    }).encode()


async def _post_webhook(client: httpx.AsyncClient, payload: bytes, *, sign: bool = True) -> httpx.Response:
    headers = {"Content-Type": "application/json"}
    headers["Stripe-Signature"] = _sign(payload) if sign else "t=1,v1=deadbeef"
    return await client.post("/api/credits/webhook", content=payload, headers=headers)


def _sub_checkout_event(*, user_id: uuid.UUID, subscription_id: str, customer_id: str = "cus_test",
                        amount_total: int = 999, event_id: str | None = None) -> bytes:
    """A synthetic mode=subscription checkout.session.completed (the activation event)."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    _event_ids.append(eid)
    return json.dumps({
        "id": eid, "object": "event", "type": "checkout.session.completed", "created": int(time.time()),
        "data": {"object": {
            "id": f"cs_{uuid.uuid4().hex}", "object": "checkout.session", "mode": "subscription",
            "subscription": subscription_id, "customer": customer_id, "amount_total": amount_total,
            "metadata": {"user_id": str(user_id)},
        }},
    }).encode()


def _invoice_paid_event(*, subscription_id: str, period_end: int, amount_paid: int = 999,
                        event_id: str | None = None) -> bytes:
    """A synthetic invoice.paid (the periodic allowance reset)."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    _event_ids.append(eid)
    return json.dumps({
        "id": eid, "object": "event", "type": "invoice.paid", "created": int(time.time()),
        "data": {"object": {
            "id": f"in_{uuid.uuid4().hex}", "object": "invoice", "subscription": subscription_id,
            "amount_paid": amount_paid, "lines": {"data": [{"period": {"end": period_end}}]},
        }},
    }).encode()


def _sub_deleted_event(*, subscription_id: str, period_end: int, event_id: str | None = None) -> bytes:
    """A synthetic customer.subscription.deleted (cancellation)."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    _event_ids.append(eid)
    return json.dumps({
        "id": eid, "object": "event", "type": "customer.subscription.deleted", "created": int(time.time()),
        "data": {"object": {
            "id": subscription_id, "object": "subscription", "status": "canceled",
            "cancel_at_period_end": False, "current_period_end": period_end,
        }},
    }).encode()


def _invoice_payment_failed_event(*, subscription_id: str, invoice_id: str, event_id: str | None = None) -> bytes:
    """A synthetic invoice.payment_failed (a failed renewal). invoice_id is fixed so two failed events for
    the SAME invoice (Stripe dunning) can prove the informational row is idempotent on the invoice."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    _event_ids.append(eid)
    return json.dumps({
        "id": eid, "object": "event", "type": "invoice.payment_failed", "created": int(time.time()),
        "data": {"object": {
            "id": invoice_id, "object": "invoice", "subscription": subscription_id,
        }},
    }).encode()


async def _balance(user_id: uuid.UUID) -> int:
    async with async_session_factory() as s:
        return await CreditsService(CreditsRepository(s)).get_balance(user_id)


async def _wallet(user_id: uuid.UUID) -> Wallet | None:
    async with async_session_factory() as s:
        return await s.scalar(select(Wallet).where(Wallet.user_id == user_id))


async def _topup_count(user_id: uuid.UUID) -> int:
    async with async_session_factory() as s:
        wallet = await s.scalar(select(Wallet).where(Wallet.user_id == user_id))
        if wallet is None:
            return 0
        rows = await s.scalars(
            select(CreditTransaction).where(
                CreditTransaction.wallet_id == wallet.id, CreditTransaction.kind == "topup"
            )
        )
        return len(list(rows))


async def _txs_by_kind(user_id: uuid.UUID, kind: str) -> list[CreditTransaction]:
    """The ledger rows of one kind for a user's wallet, oldest first (for the subscription-lifecycle asserts)."""
    async with async_session_factory() as s:
        wallet = await s.scalar(select(Wallet).where(Wallet.user_id == user_id))
        if wallet is None:
            return []
        rows = await s.scalars(
            select(CreditTransaction)
            .where(CreditTransaction.wallet_id == wallet.id, CreditTransaction.kind == kind)
            .order_by(CreditTransaction.created_at)
        )
        return list(rows)


async def run() -> None:
    limiter.enabled = False
    settings = get_settings()
    settings.stripe_webhook_secret = _WEBHOOK_SECRET

    email = f"credit-flow-{uuid.uuid4().hex[:10]}@example.com"
    sub_email = f"credit-flow-sub-{uuid.uuid4().hex[:10]}@example.com"
    async with async_session_factory() as s:
        user = User(id=uuid.uuid4(), name="Credit Flow", email=email)
        s.add(user)
        await s.commit()
        user_id = user.id

    pi_1 = f"pi_{uuid.uuid4().hex}"
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # ── 1. top-up: signed webhook credits exactly once ──
            evt1 = _event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=pi_1)
            evt1_id = json.loads(evt1)["id"]
            r = await _post_webhook(client, evt1)
            check("topup webhook -> 200", r.status_code == 200, r.text[:160])
            check("balance up by the pack credits (500)", await _balance(user_id) == 500, str(await _balance(user_id)))
            check("exactly one topup row", await _topup_count(user_id) == 1, str(await _topup_count(user_id)))

            # topup row carries the right credits_delta + amount_cents + payment intent
            async with async_session_factory() as s:
                wallet = await s.scalar(select(Wallet).where(Wallet.user_id == user_id))
                topup = await s.scalar(
                    select(CreditTransaction).where(
                        CreditTransaction.wallet_id == wallet.id, CreditTransaction.kind == "topup"
                    )
                )
                first_topup_id = topup.id
                check("topup credits_delta == +500", topup.credits_delta == 500, str(topup.credits_delta))
                check("topup amount_cents == 500", topup.amount_cents == 500, str(topup.amount_cents))
                check("topup balance_after == 500", topup.balance_after_credits == 500, str(topup.balance_after_credits))
                check("topup records the payment intent", topup.stripe_payment_intent_id == pi_1, str(topup.stripe_payment_intent_id))
                check("topup records the event id", topup.stripe_event_id == evt1_id, str(topup.stripe_event_id))

            # ── 2. idempotency: re-POST the SAME event.id → no change, no new row ──
            r = await _post_webhook(client, evt1)
            check("resend SAME event.id -> 200", r.status_code == 200, r.text[:160])
            check("balance unchanged after duplicate event", await _balance(user_id) == 500, str(await _balance(user_id)))
            check("no second topup row from duplicate event", await _topup_count(user_id) == 1, str(await _topup_count(user_id)))

            # ── 3. duplicate payment, NEW event id, SAME payment intent → still credited once ──
            evt_same_pi = _event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=pi_1)
            r = await _post_webhook(client, evt_same_pi)
            check("new event, same payment intent -> 200", r.status_code == 200, r.text[:160])
            check("balance unchanged (payment-intent unique)", await _balance(user_id) == 500, str(await _balance(user_id)))
            check("still exactly one topup row", await _topup_count(user_id) == 1, str(await _topup_count(user_id)))

            # ── 4. a genuinely new payment (distinct intent) DOES credit ──
            pi_2 = f"pi_{uuid.uuid4().hex}"
            r = await _post_webhook(client, _event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=pi_2))
            check("second genuine payment -> 200", r.status_code == 200, r.text[:160])
            check("balance now 1000", await _balance(user_id) == 1000, str(await _balance(user_id)))
            check("two topup rows", await _topup_count(user_id) == 2, str(await _topup_count(user_id)))

            # ── 5. bad signature → 400, no credit ──
            r = await _post_webhook(client, _event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=f"pi_{uuid.uuid4().hex}"), sign=False)
            check("bad signature -> 400", r.status_code == 400, str(r.status_code))
            check("balance unchanged after bad signature", await _balance(user_id) == 1000, str(await _balance(user_id)))

            # ── 6. unpaid / no-metadata → 200, no credit, no crash ──
            r = await _post_webhook(client, _event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=f"pi_{uuid.uuid4().hex}", payment_status="unpaid"))
            check("unpaid session -> 200 no credit", r.status_code == 200 and await _balance(user_id) == 1000, r.text[:120])
            r = await _post_webhook(client, _event(user_id=user_id, pack_id="p5", amount_total=500, payment_intent=f"pi_{uuid.uuid4().hex}", with_metadata=False))
            check("no-metadata fixture -> 200 no credit, no crash", r.status_code == 200 and await _balance(user_id) == 1000, r.text[:120])

            # ── 7. amount mismatch → refuse to credit ──
            r = await _post_webhook(client, _event(user_id=user_id, pack_id="p5", amount_total=99, payment_intent=f"pi_{uuid.uuid4().hex}"))
            check("amount_total mismatch -> 200 no credit", r.status_code == 200 and await _balance(user_id) == 1000, str(await _balance(user_id)))

        # ── 8. spend: debit + floor + idempotency (service-level, as products will call it) ──
        spend_key = f"run_{uuid.uuid4().hex}"
        async with async_session_factory() as s:
            svc = CreditsService(CreditsRepository(s))
            tx = await svc.spend(user_id, credits=300, product_run_id=uuid.uuid4(), idempotency_key=spend_key)
            await s.commit()
            check("spend 300 -> negative row", tx.credits_delta == -300, str(tx.credits_delta))
            spent_tx_id = tx.id
        check("balance after spend == 700", await _balance(user_id) == 700, str(await _balance(user_id)))

        # idempotent: same key returns the same tx, no second debit
        async with async_session_factory() as s:
            again = await CreditsService(CreditsRepository(s)).spend(
                user_id, credits=300, product_run_id=uuid.uuid4(), idempotency_key=spend_key
            )
        check("spend is idempotent (same tx id)", again.id == spent_tx_id, f"{again.id} vs {spent_tx_id}")
        check("balance unchanged after duplicate spend", await _balance(user_id) == 700, str(await _balance(user_id)))

        # over-spend rejected, no negative balance
        async with async_session_factory() as s:
            raised = False
            try:
                await CreditsService(CreditsRepository(s)).spend(
                    user_id, credits=10_000, product_run_id=uuid.uuid4(), idempotency_key=f"run_{uuid.uuid4().hex}"
                )
            except PaymentException as exc:
                raised = exc.detail == "insufficient_credits"
        check("over-spend raises insufficient_credits", raised)
        check("balance never negative after over-spend", await _balance(user_id) == 700, str(await _balance(user_id)))

        # ── 9. refund: reversing row, original untouched ──
        async with async_session_factory() as s:
            refund_tx = await CreditsService(CreditsRepository(s)).refund(first_topup_id, reason="test refund")
            await s.commit()
            check("refund is a negative reversing row", refund_tx.credits_delta == -500, str(refund_tx.credits_delta))
            check("refund references the original", refund_tx.reverses_transaction_id == first_topup_id)
            check("refund amount_cents negative (money out)", refund_tx.amount_cents == -500, str(refund_tx.amount_cents))
        check("balance after refund == 200", await _balance(user_id) == 200, str(await _balance(user_id)))

        async with async_session_factory() as s:
            original = await s.scalar(select(CreditTransaction).where(CreditTransaction.id == first_topup_id))
            check("original top-up untouched", original.credits_delta == 500 and original.kind == "topup", str(original.credits_delta))

        # a second refund of the SAME (already fully refunded) top-up is rejected (cumulative cap)
        async with async_session_factory() as s:
            rejected = False
            try:
                await CreditsService(CreditsRepository(s)).refund(first_topup_id, reason="double refund")
            except ValidationException:
                rejected = True
        check("double-refund of the same top-up rejected", rejected)
        check("balance unchanged after rejected double-refund", await _balance(user_id) == 200, str(await _balance(user_id)))

        # ── 10. reconcile: SUM(credits_delta) == credits_balance ──
        async with async_session_factory() as s:
            wallet = await s.scalar(select(Wallet).where(Wallet.user_id == user_id))
            svc = CreditsService(CreditsRepository(s))
            reconciles = await svc.reconcile(wallet.id)
            total = await CreditsRepository(s).sum_credits_delta(wallet.id)
            check("reconcile() True (SUM == balance)", reconciles)
            check("SUM(credits_delta) == 200", total == 200, str(total))
            check("balance == 200", wallet.credits_balance == 200, str(wallet.credits_balance))

        # ── 11. CUSTOM top-up amount: the frozen-metadata credit path + validation ──
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            r = await _post_webhook(client, _event(user_id=user_id, amount_total=10000, credits=10000, payment_intent=f"pi_{uuid.uuid4().hex}"))
            check("custom topup -> 200", r.status_code == 200, r.text[:160])
            check("custom topup credits the frozen amount (200 -> 10200)", await _balance(user_id) == 10200, str(await _balance(user_id)))
            # paid amount != frozen metadata.amount_cents → refuse to credit
            r = await _post_webhook(client, _event(user_id=user_id, amount_total=10000, credits=10000, amount_cents_meta=9999, payment_intent=f"pi_{uuid.uuid4().hex}"))
            check("custom amount mismatch -> 200 no credit", r.status_code == 200 and await _balance(user_id) == 10200, str(await _balance(user_id)))

        async with async_session_factory() as s:
            svc = CreditsService(CreditsRepository(s))
            packs = await svc.list_packs()
            check("list_packs returns bounds (default 500..100000)",
                  packs["topup_min_cents"] == 500 and packs["topup_max_cents"] == 100000,
                  f"{packs['topup_min_cents']}..{packs['topup_max_cents']}")
            ALLOW = packs["subscription_allowance_credits"]  # configured monthly allowance; the lifecycle asserts derive from it
            check("list_packs exposes the plan (price 999 + a positive allowance)",
                  packs["subscription_price_cents"] == 999 and ALLOW > 0,
                  str(packs))

        # ── 12. the hybrid lifecycle: free taste -> subscribe -> allowance-first -> reset -> cancel ──
        sub_uid: uuid.UUID
        async with async_session_factory() as s:
            sub_user = User(id=uuid.uuid4(), name="Sub", email=sub_email)
            s.add(sub_user)
            await s.commit()
            sub_uid = sub_user.id

        # free taste granted once (what auth does on registration)
        async with async_session_factory() as s:
            await CreditsService(CreditsRepository(s)).ensure_free_pass(sub_uid)
            await s.commit()
        check("free taste grants 80", await _balance(sub_uid) == 80, str(await _balance(sub_uid)))
        async with async_session_factory() as s:
            await CreditsService(CreditsRepository(s)).ensure_free_pass(sub_uid)  # again -> no second grant
            await s.commit()
        check("free taste is once per account", await _balance(sub_uid) == 80, str(await _balance(sub_uid)))

        stripe_sub_id = f"sub_{uuid.uuid4().hex}"
        period_end = int(time.time()) + 30 * 86400
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # subscribe (mode=subscription checkout) -> sub active + allowance set to 1000
            r = await _post_webhook(client, _sub_checkout_event(user_id=sub_uid, subscription_id=stripe_sub_id))
            check("subscribe webhook -> 200", r.status_code == 200, r.text[:160])
            w = await _wallet(sub_uid)
            check(f"subscribe sets allowance to {ALLOW}", w.allowance_credits == ALLOW, str(w.allowance_credits))
            check("subscribe leaves purchased (free taste) at 80", w.credits_balance == 80, str(w.credits_balance))
            check(f"spendable = allowance + purchased ({ALLOW + 80})", await _balance(sub_uid) == ALLOW + 80, str(await _balance(sub_uid)))
            async with async_session_factory() as s:
                sub = await s.scalar(select(Subscription).where(Subscription.user_id == sub_uid))
                check("subscription row active", sub is not None and sub.status == "active", str(sub and sub.status))
            started = await _txs_by_kind(sub_uid, "subscription_started")
            check("subscribe writes one subscription_started row", len(started) == 1, str(len(started)))
            check("subscription_started carries interval=monthly",
                  bool(started) and started[0].interval == "monthly", started and started[0].interval)

            # allowance-first spend: 50 comes entirely from the allowance, purchased untouched
            async with async_session_factory() as s:
                await CreditsService(CreditsRepository(s)).spend(
                    sub_uid, credits=50, product_run_id=uuid.uuid4(), idempotency_key=f"run_{uuid.uuid4().hex}")
                await s.commit()
            w = await _wallet(sub_uid)
            check(f"spend drew from allowance first ({ALLOW - 50})", w.allowance_credits == ALLOW - 50, str(w.allowance_credits))
            check("spend left purchased untouched (80)", w.credits_balance == 80, str(w.credits_balance))

            # invoice.paid resets the allowance to 1000 (set, not add) and is idempotent on the event id
            inv_evt = _invoice_paid_event(subscription_id=stripe_sub_id, period_end=period_end)
            r = await _post_webhook(client, inv_evt)
            check("invoice.paid -> 200", r.status_code == 200, r.text[:160])
            w = await _wallet(sub_uid)
            check(f"invoice.paid RESETS allowance to {ALLOW} (set, not add)", w.allowance_credits == ALLOW, str(w.allowance_credits))
            r = await _post_webhook(client, inv_evt)  # same event id -> idempotent, no second reset
            check("duplicate invoice.paid is idempotent", r.status_code == 200, r.text[:160])
            check(f"allowance still {ALLOW} after duplicate invoice", (await _wallet(sub_uid)).allowance_credits == ALLOW, "")
            renewed = await _txs_by_kind(sub_uid, "subscription_renewed")
            check("renewal writes exactly one subscription_renewed row (idempotent on duplicate)",
                  len(renewed) == 1, str(len(renewed)))
            check("subscription_renewed carries interval + euro charged",
                  bool(renewed) and renewed[0].interval == "monthly" and renewed[0].amount_cents == 999,
                  renewed and f"{renewed[0].interval}/{renewed[0].amount_cents}")

            # overage spend: ALLOW + 50 drains the allowance then dips 50 into purchased (80 -> 30)
            async with async_session_factory() as s:
                await CreditsService(CreditsRepository(s)).spend(
                    sub_uid, credits=ALLOW + 50, product_run_id=uuid.uuid4(), idempotency_key=f"run_{uuid.uuid4().hex}")
                await s.commit()
            w = await _wallet(sub_uid)
            check("overage drains allowance to 0", w.allowance_credits == 0, str(w.allowance_credits))
            check("overage dips into purchased (80 -> 30)", w.credits_balance == 30, str(w.credits_balance))

            # failed renewal: status past_due + ONE zero-credit informational row, idempotent on the invoice id
            failed_invoice = f"in_{uuid.uuid4().hex}"
            r = await _post_webhook(client, _invoice_payment_failed_event(subscription_id=stripe_sub_id, invoice_id=failed_invoice))
            check("payment_failed webhook -> 200", r.status_code == 200, r.text[:160])
            r = await _post_webhook(client, _invoice_payment_failed_event(subscription_id=stripe_sub_id, invoice_id=failed_invoice))
            check("repeated dunning on same invoice -> 200", r.status_code == 200, r.text[:160])
            failed = await _txs_by_kind(sub_uid, "subscription_payment_failed")
            check("one subscription_payment_failed row per invoice (idempotent on invoice id)", len(failed) == 1, str(len(failed)))
            check("payment_failed row is informational (zero credits)", bool(failed) and failed[0].credits_delta == 0, failed and str(failed[0].credits_delta))
            check("payment_failed leaves the balance unchanged (30 purchased)", (await _wallet(sub_uid)).credits_balance == 30, "")
            async with async_session_factory() as s:
                sub = await s.scalar(select(Subscription).where(Subscription.user_id == sub_uid))
                check("subscription marked past_due", sub is not None and sub.status == "past_due", str(sub and sub.status))

            # cancel: status canceled; purchased credits kept; allowance not refilled
            r = await _post_webhook(client, _sub_deleted_event(subscription_id=stripe_sub_id, period_end=period_end))
            check("cancel webhook -> 200", r.status_code == 200, r.text[:160])
            async with async_session_factory() as s:
                sub = await s.scalar(select(Subscription).where(Subscription.user_id == sub_uid))
                check("subscription canceled", sub is not None and sub.status == "canceled", str(sub and sub.status))
            check("purchased credits survive cancellation (30)", (await _wallet(sub_uid)).credits_balance == 30, "")
            canceled = await _txs_by_kind(sub_uid, "subscription_canceled")
            check("cancellation writes one zero-credit subscription_canceled row", len(canceled) == 1, str(len(canceled)))
            check("subscription_canceled is informational (zero credits) + carries interval",
                  bool(canceled) and canceled[0].credits_delta == 0 and canceled[0].interval == "monthly",
                  canceled and f"{canceled[0].credits_delta}/{canceled[0].interval}")
            # the zero-credit lifecycle rows must not break the reconcile invariant
            async with async_session_factory() as s:
                wlt = await s.scalar(select(Wallet).where(Wallet.user_id == sub_uid))
                ok = await CreditsService(CreditsRepository(s)).reconcile(wlt.id)
            check("ledger reconciles with the zero-credit lifecycle rows present", ok)

            # Model C: a canceled wallet is FROZEN. The 30 purchased credits are preserved but cannot be
            # spent without an active subscription; the run is refused with subscription_inactive.
            async with async_session_factory() as s:
                frozen = False
                try:
                    await CreditsService(CreditsRepository(s)).spend(
                        sub_uid, credits=10, product_run_id=uuid.uuid4(), idempotency_key=f"frozen_{uuid.uuid4().hex}"
                    )
                except PaymentException as exc:
                    frozen = exc.code == "subscription_inactive"
            check("Model C: spend on a canceled wallet -> subscription_inactive", frozen)
            check("Model C: frozen credits are preserved, not spent (30)",
                  (await _wallet(sub_uid)).credits_balance == 30, str((await _wallet(sub_uid)).credits_balance))
            async with async_session_factory() as s:
                wr = await CreditsController(CreditsService(CreditsRepository(s))).wallet(sub_uid)
            check("Model C: usable_credits = 0 when frozen, spendable still shows the held 30",
                  wr.usable_credits == 0 and wr.spendable_credits == 30, f"{wr.usable_credits}/{wr.spendable_credits}")

        # subscribe-first: a canceled user cannot buy overage credits without re-subscribing
        async with async_session_factory() as s:
            svc = CreditsService(CreditsRepository(s))
            gated = False
            try:
                await svc.create_topup(sub_uid, pack_id="p5")
            except ConflictException as exc:
                gated = exc.detail and "subscription" in str(exc.code)
            check("top-up after cancel -> subscription_required", gated)

        # ── 13. top-up validation (run while subscribed, so the gate passes and input rules are reached) ──
        async with async_session_factory() as s:
            # re-activate sub_user directly so the validation (not the gate) is what is exercised
            await s.execute(
                Subscription.__table__.update()
                .where(Subscription.user_id == sub_uid)
                .values(status="active")
            )
            await s.commit()

        # Model C: re-subscribing unfreezes the same credits — they spend normally again (30 -> 20).
        async with async_session_factory() as s:
            await CreditsService(CreditsRepository(s)).spend(
                sub_uid, credits=10, product_run_id=uuid.uuid4(), idempotency_key=f"unfroze_{uuid.uuid4().hex}"
            )
            await s.commit()
        check("Model C: re-subscribe unfreezes spend (30 -> 20)",
              (await _wallet(sub_uid)).credits_balance == 20, str((await _wallet(sub_uid)).credits_balance))
        async with async_session_factory() as s:
            wr2 = await CreditsController(CreditsService(CreditsRepository(s))).wallet(sub_uid)
        check("Model C: usable_credits == spendable (20) once active again",
              wr2.usable_credits == 20 and wr2.spendable_credits == 20, f"{wr2.usable_credits}/{wr2.spendable_credits}")

        async with async_session_factory() as s:
            svc = CreditsService(CreditsRepository(s))
            min_c, max_c = 500, 100_000

            async def _expect_invalid(name: str, **kwargs) -> None:
                bad = False
                try:
                    await svc.create_topup(sub_uid, **kwargs)
                except ValidationException:
                    bad = True
                check(name, bad)

            await _expect_invalid("topup with neither pack nor amount -> invalid")
            await _expect_invalid("topup with BOTH pack and amount -> invalid", pack_id="p5", amount_cents=500)
            await _expect_invalid("custom amount below min -> invalid", amount_cents=min_c - 1)
            await _expect_invalid("custom amount above max -> invalid", amount_cents=max_c + 1)

            w = await _wallet(sub_uid)
            check("reconcile holds for the subscribed wallet (SUM == allowance + purchased)",
                  await svc.reconcile(w.id))

        async with async_session_factory() as s:
            wallet = await s.scalar(select(Wallet).where(Wallet.user_id == user_id))
            check("reconcile still holds after custom topup", await CreditsService(CreditsRepository(s)).reconcile(wallet.id))
    finally:
        # cleanup: user cascade drops wallet + ledger + subscription; remove our stripe_events explicitly
        async with async_session_factory() as s:
            if _event_ids:
                await s.execute(delete(StripeEvent).where(StripeEvent.stripe_event_id.in_(_event_ids)))
            await s.execute(delete(User).where(User.email.in_([email, sub_email])))
            await s.commit()


def main() -> None:
    asyncio.run(run())
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {', '.join(_failures)}")
        sys.exit(1)
    print("ALL credit-flow CHECKS PASSED")


if __name__ == "__main__":
    main()
