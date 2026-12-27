"""@fileoverview Narrated end-to-end simulation of the credit/subscription GATE. PASS/FAIL, exits 1 on failure.

Walks the four owner journeys the operator wants to see, narrating at each "run a product" moment exactly
what the owner sees: the product runs, or one of the three gate states (Subscribe / Top up / Resubscribe)
carrying him to the account page. The gate is enforced at the credit SPEND step, BEFORE any AI call, so
spending raw credits fully exercises it without spending a single Claude token (offline + free).

  1. A new owner, free credits, then the Subscribe gate (a contract reading is more than half the free taste,
     so the second one is blocked, but the remainder is NOT locked).
  2. The free credits are usable with no subscription, until they hit zero (then Subscribe).
  3. Subscribe, drain the whole monthly allowance, the Top up gate appears (active plan, just short).
  4. Subscribe then cancel: the held credits freeze (Resubscribe gate); resubscribing unfreezes them.

Each step asserts BOTH the frontend gate (`gateFor`, mirrored here) AND the backend spend result (the 402
code), so the two are proven to agree: subscribe/topup ride on `insufficient_credits`, resubscribe on
`subscription_inactive`.

Run from backend/ AFTER `alembic upgrade head`:
    .venv/bin/python -m scripts.simulate_subscription_gate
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
from app.core.exceptions import PaymentException
from app.core.rate_limit import limiter
from app.db.models.credit import StripeEvent, Subscription
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from app.main import app

_WEBHOOK_SECRET = "whsec_sim_subscription_gate"
_failures: list[str] = []
_event_ids: list[str] = []

SCAN = 50  # Understand and Sign: one contract reading
QUESTION = 5  # Knowledge Assistant: one answered question

_BTN = {
    "subscribe": ("Subscribe", "/account?subscribe=needed"),
    "topup": ("Top up", "/account?topup=needed"),
    "resubscribe": ("Resubscribe", "/account?subscribe=needed"),
}


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"      [{status}] {name}{f' - {detail}' if detail and not condition else ''}")
    if not condition:
        _failures.append(name)


def _sign(payload: bytes) -> str:
    ts = int(time.time())
    sig = hmac.new(_WEBHOOK_SECRET.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def _sub_checkout_event(*, user_id: uuid.UUID, subscription_id: str) -> bytes:
    """A synthetic mode=subscription checkout.session.completed (the activation event)."""
    eid = f"evt_{uuid.uuid4().hex}"
    _event_ids.append(eid)
    return json.dumps({
        "id": eid, "object": "event", "type": "checkout.session.completed", "created": int(time.time()),
        "data": {"object": {
            "id": f"cs_{uuid.uuid4().hex}", "object": "checkout.session", "mode": "subscription",
            "subscription": subscription_id, "customer": "cus_sim", "amount_total": 999,
            "metadata": {"user_id": str(user_id)},
        }},
    }).encode()


def _sub_deleted_event(*, subscription_id: str, period_end: int) -> bytes:
    """A synthetic customer.subscription.deleted (cancellation)."""
    eid = f"evt_{uuid.uuid4().hex}"
    _event_ids.append(eid)
    return json.dumps({
        "id": eid, "object": "event", "type": "customer.subscription.deleted", "created": int(time.time()),
        "data": {"object": {
            "id": subscription_id, "object": "subscription", "status": "canceled",
            "cancel_at_period_end": False, "current_period_end": period_end,
        }},
    }).encode()


async def _post_webhook(client: httpx.AsyncClient, payload: bytes) -> httpx.Response:
    return await client.post(
        "/api/credits/webhook", content=payload,
        headers={"Content-Type": "application/json", "Stripe-Signature": _sign(payload)},
    )


async def _balance(user_id: uuid.UUID) -> int:
    async with async_session_factory() as s:
        return await CreditsService(CreditsRepository(s)).get_balance(user_id)


async def _status(user_id: uuid.UUID) -> str | None:
    async with async_session_factory() as s:
        sub = await s.scalar(select(Subscription).where(Subscription.user_id == user_id))
        return sub.status if sub else None


def _gate(spendable: int, status: str | None, cost: int) -> tuple[bool, str | None]:
    """The frontend `gateFor`, mirrored exactly: a run needs an access-granting subscription AND enough
    credits; otherwise it picks the door the owner sees."""
    grants = status is None or status in ("active", "past_due")
    is_active = status == "active"
    can_run = grants and spendable >= cost
    needs = None if can_run else ("topup" if is_active else ("subscribe" if grants else "resubscribe"))
    return can_run, needs


async def _spend(user_id: uuid.UUID, cost: int) -> None:
    async with async_session_factory() as s:
        await CreditsService(CreditsRepository(s)).spend(
            user_id, credits=cost, product_run_id=uuid.uuid4(), idempotency_key=f"sim_{uuid.uuid4().hex}")
        await s.commit()


async def _blocked_code(user_id: uuid.UUID, cost: int) -> str | None:
    """Attempt the spend that the gate just refused, returning the backend's 402 code (None if it slipped)."""
    async with async_session_factory() as s:
        try:
            await CreditsService(CreditsRepository(s)).spend(
                user_id, credits=cost, product_run_id=uuid.uuid4(), idempotency_key=f"sim_{uuid.uuid4().hex}")
            return None
        except PaymentException as exc:
            return exc.code


async def run_product(user_id: uuid.UUID, cost: int, label: str) -> tuple[str, str | None]:
    """Mirror the product page: read the wallet, decide the gate, then run (spend) or block. On a block,
    cross-check the backend refuses with the matching 402 code."""
    spendable = await _balance(user_id)
    status = await _status(user_id)
    can_run, needs = _gate(spendable, status, cost)
    if can_run:
        await _spend(user_id, cost)
        print(f"      -> {label} ({cost} cr): RUNS. {await _balance(user_id)} credits left.")
        return "ran", None
    btn, route = _BTN[needs]
    code = await _blocked_code(user_id, cost)
    print(f"      -> {label} ({cost} cr): BLOCKED -> [{btn}] {route}   (backend refuses: 402 {code})")
    return needs, code


async def run() -> None:
    limiter.enabled = False
    settings = get_settings()
    settings.stripe_webhook_secret = _WEBHOOK_SECRET

    emails = {k: f"sim-{k}-{uuid.uuid4().hex[:8]}@example.com" for k in ("trial", "drain", "freeze")}
    async with async_session_factory() as s:
        users = {k: User(id=uuid.uuid4(), name=k.title(), email=v) for k, v in emails.items()}
        s.add_all(users.values())
        await s.commit()
        ids = {k: u.id for k, u in users.items()}
    for uid in ids.values():
        async with async_session_factory() as s:
            await CreditsService(CreditsRepository(s)).ensure_free_pass(uid)
            await s.commit()

    period_end = int(time.time()) + 30 * 86400
    transport = httpx.ASGITransport(app=app)
    try:
        # ── SCENARIO 1: a new owner, free credits, then the Subscribe gate ──
        trial = ids["trial"]
        print("\n=== SCENARIO 1: a new owner spends free credits, then meets the Subscribe gate ===")
        free = await _balance(trial)
        print(f"   New owner registers. Free taste: {free} credits. No subscription.")
        check("free taste granted (80)", free == 80, str(free))
        out, _ = await run_product(trial, SCAN, "Read a contract")
        check("first contract reading runs on free credits, no subscription", out == "ran")
        out, code = await run_product(trial, SCAN, "Read a contract")
        check("second reading blocked -> Subscribe", out == "subscribe")
        check("backend refuses it as insufficient_credits (short, never subscribed)", code == "insufficient_credits")
        print(f"   This is NOT 'trial used up': the owner still holds {await _balance(trial)} free credits.")
        print("   A reading (50) is more than half of 80, so a second one cannot fit. The rest is not locked:")

        # ── SCENARIO 2: free credits are usable with no subscription, down to zero ──
        print("\n=== SCENARIO 2: the free credits are usable with no subscription, until they hit zero ===")
        ran = 0
        while (await _balance(trial)) >= QUESTION:
            await _spend(trial, QUESTION)
            ran += 1
        print(f"   Owner answers {ran} questions on the leftover free credits (no subscription). "
              f"Balance now {await _balance(trial)}.")
        check("free credits spent freely with no subscription, drained to < one question", (await _balance(trial)) < QUESTION)
        out, code = await run_product(trial, QUESTION, "Answer a question")
        check("free taste exhausted -> Subscribe gate", out == "subscribe")
        check("backend refuses it as insufficient_credits", code == "insufficient_credits")

        # ── SCENARIO 3: subscribe, drain the whole allowance, the Top up gate appears ──
        drain = ids["drain"]
        print("\n=== SCENARIO 3: subscribe, drain the whole monthly allowance, the Top up gate appears ===")
        stripe_sub = f"sub_{uuid.uuid4().hex}"
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r = await _post_webhook(client, _sub_checkout_event(user_id=drain, subscription_id=stripe_sub))
            check("subscribe webhook -> 200", r.status_code == 200, r.text[:120])
        spendable = await _balance(drain)
        print(f"   Owner subscribes. Spendable now {spendable} credits (monthly allowance + the held free taste), plan active.")
        check("subscribing makes a real allowance available (>= 1000)", spendable >= 1000, str(spendable))
        await run_product(drain, SCAN, "Read a contract")
        await run_product(drain, QUESTION, "Answer a question")
        await _spend(drain, await _balance(drain))  # a heavy month: drain the rest to zero
        print(f"   After a heavy month the owner has drained the allowance to {await _balance(drain)} credits, still subscribed.")
        out, code = await run_product(drain, SCAN, "Read a contract")
        check("out of credits but still subscribed -> Top up gate (not Subscribe)", out == "topup")
        check("backend refuses it as insufficient_credits (short, plan active)", code == "insufficient_credits")

        # ── SCENARIO 4: subscribe then cancel -> credits freeze (Resubscribe); resubscribing unfreezes ──
        freeze = ids["freeze"]
        print("\n=== SCENARIO 4: subscribe then cancel -> credits freeze (Resubscribe), resubscribing unfreezes ===")
        stripe_sub_f = f"sub_{uuid.uuid4().hex}"
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r = await _post_webhook(client, _sub_checkout_event(user_id=freeze, subscription_id=stripe_sub_f))
            check("subscribe webhook -> 200", r.status_code == 200, r.text[:120])
        await run_product(freeze, SCAN, "Read a contract")
        held = await _balance(freeze)
        print(f"   Owner is subscribed with {held} credits and runs products freely.")
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r = await _post_webhook(client, _sub_deleted_event(subscription_id=stripe_sub_f, period_end=period_end))
            check("cancel webhook -> 200", r.status_code == 200, r.text[:120])
        print(f"   Owner cancels. The held {await _balance(freeze)} credits are preserved but frozen, plan canceled.")
        check("credits preserved on cancel, not destroyed", (await _balance(freeze)) == held, str(await _balance(freeze)))
        out, code = await run_product(freeze, SCAN, "Read a contract")
        check("canceled but funded -> Resubscribe gate (credits frozen)", out == "resubscribe")
        check("backend refuses it as subscription_inactive (frozen, not short)", code == "subscription_inactive")
        async with async_session_factory() as s:
            await s.execute(Subscription.__table__.update().where(Subscription.user_id == freeze).values(status="active"))
            await s.commit()
        print("   Owner resubscribes (plan active again).")
        out, _ = await run_product(freeze, SCAN, "Read a contract")
        check("resubscribing unfreezes the same credits -> runs again", out == "ran")
    finally:
        async with async_session_factory() as s:
            if _event_ids:
                await s.execute(delete(StripeEvent).where(StripeEvent.stripe_event_id.in_(_event_ids)))
            await s.execute(delete(User).where(User.email.in_(list(emails.values()))))
            await s.commit()


def main() -> None:
    asyncio.run(run())
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {', '.join(_failures)}")
        sys.exit(1)
    print("ALL gate-simulation CHECKS PASSED")


if __name__ == "__main__":
    main()
