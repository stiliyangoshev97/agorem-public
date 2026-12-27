"""Smoke test for Transactional & Lifecycle Emails. Offline, PASS/FAIL, exits 1 on failure.

Covers the load-bearing behaviour: a brand-new account gets exactly one welcome email (naming its free
credits + linking the diagnostic) and a returning login gets none; each Stripe webhook event sends exactly
one matching client email on first processing and none on a duplicate; the create-invoice skips the renewal
email; the cancellation-scheduled vs ended split; payment-failed mails once per invoice; every rendered
body is dash-free; and a raising mail send never breaks the webhook (best-effort). The emails are captured
at the module's `send_email` boundary (real HTML rendered), so the dash lint runs over real output.

Run from backend/ AFTER `alembic upgrade head`:
    .venv/bin/python -m scripts.smoke_account_emails
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import sys
import time
import uuid
from typing import Any

import httpx
from sqlalchemy import delete, select

from app.config import get_settings
from app.core.rate_limit import limiter
from app.db.models.credit import CreditTransaction, StripeEvent, Subscription, Wallet
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.auth import auth_emails
from app.features.auth.auth_repository import AuthRepository
from app.features.auth.auth_service import AuthService
from app.features.credits import credits_emails
from app.main import app

_WEBHOOK_SECRET = "whsec_smoke_account_emails_secret"
_DASHES = ("—", "–", "―", "--")  # em, en, horizontal bar, double hyphen
_failures: list[str] = []
_event_ids: list[str] = []
_user_ids: list[uuid.UUID] = []

# Captured outbound mail: every credits/auth email renders through send_email, which we replace here.
_sent: list[dict[str, Any]] = []


async def _capture(*, to: str, subject: str, html: str, **_: Any) -> None:
    _sent.append({"to": to, "subject": subject, "html": html})


def check(name: str, condition: bool, detail: str = "") -> None:
    print(f"[{'PASS' if condition else 'FAIL'}] {name}{f' - {detail}' if detail and not condition else ''}")
    if not condition:
        _failures.append(name)


def _by_subject(fragment: str) -> list[dict[str, Any]]:
    return [m for m in _sent if fragment in m["subject"]]


def _visible(html: str) -> str:
    """Strip tags so the dash lint runs over the visible copy, not benign scaffolding attributes."""
    return re.sub(r"<[^>]+>", " ", html)


def _dash_free(msg: dict[str, Any]) -> bool:
    blob = msg["subject"] + " " + _visible(msg["html"])
    return not any(d in blob for d in _DASHES)


def _sign(payload: bytes) -> str:
    ts = int(time.time())
    sig = hmac.new(_WEBHOOK_SECRET.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


async def _post(client: httpx.AsyncClient, payload: bytes) -> httpx.Response:
    return await client.post(
        "/api/credits/webhook",
        content=payload,
        headers={"Content-Type": "application/json", "Stripe-Signature": _sign(payload)},
    )


def _envelope(event_type: str, obj: dict, *, event_id: str | None = None) -> bytes:
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    _event_ids.append(eid)
    return json.dumps(
        {"id": eid, "object": "event", "type": event_type, "created": int(time.time()),
         "data": {"object": obj}}
    ).encode()


def _topup_event(*, user_id: uuid.UUID, credits: int) -> bytes:
    return _envelope("checkout.session.completed", {
        "id": f"cs_{uuid.uuid4().hex}", "object": "checkout.session", "payment_status": "paid",
        "amount_total": credits, "payment_intent": f"pi_{uuid.uuid4().hex}",
        "metadata": {"user_id": str(user_id), "credits": str(credits), "amount_cents": str(credits)},
    })


def _sub_checkout_event(*, user_id: uuid.UUID, subscription_id: str, event_id: str | None = None) -> bytes:
    return _envelope("checkout.session.completed", {
        "id": f"cs_{uuid.uuid4().hex}", "object": "checkout.session", "mode": "subscription",
        "subscription": subscription_id, "customer": "cus_smoke", "amount_total": 999,
        "metadata": {"user_id": str(user_id)},
    }, event_id=event_id)


def _invoice_paid_event(*, subscription_id: str, period_end: int, create: bool = False) -> bytes:
    obj = {
        "id": f"in_{uuid.uuid4().hex}", "object": "invoice", "subscription": subscription_id,
        "amount_paid": 999, "lines": {"data": [{"period": {"end": period_end}}]},
    }
    if create:
        obj["billing_reason"] = "subscription_create"
    return _envelope("invoice.paid", obj)


def _sub_cancel_scheduled_event(*, subscription_id: str, period_end: int) -> bytes:
    return _envelope("customer.subscription.updated", {
        "id": subscription_id, "object": "subscription", "status": "active",
        "cancel_at_period_end": True, "current_period_end": period_end,
    })


def _sub_deleted_event(*, subscription_id: str, period_end: int) -> bytes:
    return _envelope("customer.subscription.deleted", {
        "id": subscription_id, "object": "subscription", "status": "canceled",
        "cancel_at_period_end": False, "current_period_end": period_end,
    })


def _payment_failed_event(*, subscription_id: str, invoice_id: str) -> bytes:
    return _envelope("invoice.payment_failed", {
        "id": invoice_id, "object": "invoice", "subscription": subscription_id,
    })


async def _insert_user() -> uuid.UUID:
    uid = uuid.uuid4()
    async with async_session_factory() as s:
        s.add(User(id=uid, name="Webhook User", email=f"txn-{uuid.uuid4().hex[:10]}@example.com"))
        await s.commit()
    _user_ids.append(uid)
    return uid


async def run() -> None:
    limiter.enabled = False
    settings = get_settings()
    settings.stripe_webhook_secret = _WEBHOOK_SECRET
    credits_emails.send_email = _capture  # type: ignore[assignment]
    auth_emails.send_email = _capture  # type: ignore[assignment]

    # ── 1. Welcome email: a brand-new account gets exactly one; a returning login gets none ──
    new_email = f"welcome-{uuid.uuid4().hex[:10]}@example.com"
    async with async_session_factory() as s:
        await AuthService(AuthRepository(s))._login(
            email=new_email, name="Marco", existing=None, terms_version=settings.terms_version)
        await s.commit()
    welcomes = _by_subject("Welcome to Agorem")
    check("brand-new account -> exactly one welcome email", len(welcomes) == 1, str(len(welcomes)))
    check("welcome names the free credits (80)", bool(welcomes) and "80" in welcomes[0]["html"], "")
    check("welcome links the diagnostic", bool(welcomes) and "/diagnostic" in welcomes[0]["html"], "")
    check("welcome greets by name", bool(welcomes) and "Marco" in welcomes[0]["html"], "")
    check("welcome is dash-free", bool(welcomes) and _dash_free(welcomes[0]), "")

    async with async_session_factory() as s:
        u = await s.scalar(select(User).where(User.email == new_email))
        _user_ids.append(u.id)

    async with async_session_factory() as s:
        await AuthService(AuthRepository(s))._login(
            email=new_email, name="Marco", existing=None)
        await s.commit()
    check("returning login -> no second welcome email", len(_by_subject("Welcome to Agorem")) == 1, str(len(_by_subject("Welcome to Agorem"))))

    period_end = int(time.time()) + 30 * 86400
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # ── 3. Subscriber A: started -> create-invoice (no renewal mail) -> renewal -> scheduled -> ended ──
        uid_a = await _insert_user()
        sub_a = f"sub_{uuid.uuid4().hex}"

        started_evt = _sub_checkout_event(user_id=uid_a, subscription_id=sub_a)
        r = await _post(client, started_evt)
        check("subscribe webhook -> 200", r.status_code == 200, r.text[:160])
        started = _by_subject("Your subscription is active")
        check("subscribe -> one started email", len(started) == 1, str(len(started)))
        check("started email mentions the period (month)", bool(started) and "month" in started[0]["html"], "")
        check("started email is dash-free", bool(started) and _dash_free(started[0]), "")

        r = await _post(client, started_evt)  # same event id -> idempotent
        check("duplicate subscribe -> no second started email", len(_by_subject("Your subscription is active")) == 1, "")

        r = await _post(client, _invoice_paid_event(subscription_id=sub_a, period_end=period_end, create=True))
        check("create-invoice -> 200", r.status_code == 200, r.text[:160])
        check("create-invoice sends NO renewal email", len(_by_subject("Your credits are refreshed")) == 0, "")

        r = await _post(client, _invoice_paid_event(subscription_id=sub_a, period_end=period_end))
        check("renewal invoice -> 200", r.status_code == 200, r.text[:160])
        renewed = _by_subject("Your credits are refreshed")
        check("renewal -> one renewed email", len(renewed) == 1, str(len(renewed)))
        check("renewed email is dash-free", bool(renewed) and _dash_free(renewed[0]), "")

        r = await _post(client, _sub_cancel_scheduled_event(subscription_id=sub_a, period_end=period_end))
        check("cancel-scheduled webhook -> 200", r.status_code == 200, r.text[:160])
        scheduled = _by_subject("Your subscription is set to end")
        check("cancel scheduled -> one 'set to end' email", len(scheduled) == 1, str(len(scheduled)))
        check("scheduled email is dash-free", bool(scheduled) and _dash_free(scheduled[0]), "")

        r = await _post(client, _sub_deleted_event(subscription_id=sub_a, period_end=period_end))
        check("subscription deleted -> 200", r.status_code == 200, r.text[:160])
        ended = _by_subject("Your subscription has ended")
        check("subscription ended -> one ended email", len(ended) == 1, str(len(ended)))
        check("ended email is dash-free", bool(ended) and _dash_free(ended[0]), "")

        # ── 4. Subscriber B: payment_failed twice on the same invoice -> one failed email ──
        uid_b = await _insert_user()
        sub_b = f"sub_{uuid.uuid4().hex}"
        await _post(client, _sub_checkout_event(user_id=uid_b, subscription_id=sub_b))
        failed_invoice = f"in_{uuid.uuid4().hex}"
        r = await _post(client, _payment_failed_event(subscription_id=sub_b, invoice_id=failed_invoice))
        check("payment_failed webhook -> 200", r.status_code == 200, r.text[:160])
        r = await _post(client, _payment_failed_event(subscription_id=sub_b, invoice_id=failed_invoice))
        check("repeated dunning on same invoice -> 200", r.status_code == 200, r.text[:160])
        failed = _by_subject("We could not process your payment")
        check("payment failed -> exactly one email per invoice", len(failed) == 1, str(len(failed)))
        check("payment-failed email links the account", bool(failed) and "/account" in failed[0]["html"], "")
        check("payment-failed email is dash-free", bool(failed) and _dash_free(failed[0]), "")

        # ── 5. Top-up: credits added + new balance ──
        uid_c = await _insert_user()
        r = await _post(client, _topup_event(user_id=uid_c, credits=250))
        check("topup webhook -> 200", r.status_code == 200, r.text[:160])
        topups = _by_subject("Your credits are ready")
        check("topup -> one topup email", len(topups) == 1, str(len(topups)))
        check("topup email shows the credits added (250)", bool(topups) and "250" in topups[0]["html"], "")
        check("topup email is dash-free", bool(topups) and _dash_free(topups[0]), "")

        # ── 6. Best-effort: a raising mail send never breaks the webhook ──
        async def _boom(**_: Any) -> None:
            raise RuntimeError("mail provider down")

        credits_emails.send_email = _boom  # type: ignore[assignment]
        uid_d = await _insert_user()
        r = await _post(client, _topup_event(user_id=uid_d, credits=120))
        check("raising mail send -> webhook still 200", r.status_code == 200, r.text[:160])
        async with async_session_factory() as s:
            bal = await s.scalar(select(Wallet.credits_balance).where(Wallet.user_id == uid_d))
        check("raising mail send -> credits still applied (120)", bal == 120, str(bal))
        credits_emails.send_email = _capture  # type: ignore[assignment]


async def _cleanup() -> None:
    async with async_session_factory() as s:
        for uid in _user_ids:
            wallet = await s.scalar(select(Wallet).where(Wallet.user_id == uid))
            if wallet is not None:
                await s.execute(delete(CreditTransaction).where(CreditTransaction.wallet_id == wallet.id))
                await s.execute(delete(Wallet).where(Wallet.id == wallet.id))
            await s.execute(delete(Subscription).where(Subscription.user_id == uid))
            await s.execute(delete(User).where(User.id == uid))
        if _event_ids:
            await s.execute(delete(StripeEvent).where(StripeEvent.stripe_event_id.in_(_event_ids)))
        await s.commit()


async def main() -> None:
    try:
        await run()
    finally:
        await _cleanup()
    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s): {', '.join(_failures)}")
        sys.exit(1)
    print(f"All {len(_sent)} captured emails checked. PASS.")


if __name__ == "__main__":
    asyncio.run(main())
