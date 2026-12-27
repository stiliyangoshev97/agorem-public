"""Synthetic Stripe webhook builders + signing for the credits webhook tests.

Offline and deterministic: we control event.id / metadata / amount / payment_intent, sign with the test
secret, and POST the raw bytes through the app (ASGITransport), so the route's signature verification and
idempotency run exactly as in production. Ported from scripts/test_credit_flow.py.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid

import httpx

TEST_WEBHOOK_SECRET = "whsec_test_pytest_money_secret"


def sign(payload: bytes, secret: str = TEST_WEBHOOK_SECRET) -> str:
    """A valid Stripe-Signature header (t=<ts>,v1=<hmac-sha256>) over the RAW payload bytes."""
    ts = int(time.time())
    signed = f"{ts}.".encode() + payload
    sig = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


async def post_webhook(client: httpx.AsyncClient, payload: bytes, *, valid_signature: bool = True) -> httpx.Response:
    headers = {"Content-Type": "application/json"}
    headers["Stripe-Signature"] = sign(payload) if valid_signature else "t=1,v1=deadbeef"
    return await client.post("/api/credits/webhook", content=payload, headers=headers)


def checkout_event(
    *,
    user_id: uuid.UUID,
    amount_total: int,
    payment_intent: str,
    pack_id: str | None = None,
    credits: int | None = None,
    amount_cents_meta: int | None = None,
    payment_status: str = "paid",
    event_id: str | None = None,
    with_metadata: bool = True,
) -> tuple[bytes, str]:
    """A synthetic one-time top-up checkout.session.completed. Returns (payload_bytes, event_id)."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    obj: dict = {
        "id": f"cs_{uuid.uuid4().hex}",
        "object": "checkout.session",
        "payment_status": payment_status,
        "amount_total": amount_total,
        "payment_intent": payment_intent,
    }
    if with_metadata:
        if credits is not None:
            obj["metadata"] = {
                "user_id": str(user_id),
                "credits": str(credits),
                "amount_cents": str(amount_cents_meta if amount_cents_meta is not None else amount_total),
            }
        else:
            obj["metadata"] = {"user_id": str(user_id), "pack_id": pack_id}
    return _event(eid, "checkout.session.completed", obj), eid


def sub_checkout_event(
    *, user_id: uuid.UUID, subscription_id: str, customer_id: str = "cus_test",
    amount_total: int = 999, event_id: str | None = None,
) -> tuple[bytes, str]:
    """A synthetic mode=subscription checkout.session.completed (the activation event)."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    obj = {
        "id": f"cs_{uuid.uuid4().hex}", "object": "checkout.session", "mode": "subscription",
        "subscription": subscription_id, "customer": customer_id, "amount_total": amount_total,
        "metadata": {"user_id": str(user_id)},
    }
    return _event(eid, "checkout.session.completed", obj), eid


def invoice_paid_event(
    *, subscription_id: str, period_end: int, amount_paid: int = 999, event_id: str | None = None,
) -> tuple[bytes, str]:
    """A synthetic invoice.paid (the periodic allowance reset)."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    obj = {
        "id": f"in_{uuid.uuid4().hex}", "object": "invoice", "subscription": subscription_id,
        "amount_paid": amount_paid, "lines": {"data": [{"period": {"end": period_end}}]},
    }
    return _event(eid, "invoice.paid", obj), eid


def sub_deleted_event(*, subscription_id: str, period_end: int, event_id: str | None = None) -> tuple[bytes, str]:
    """A synthetic customer.subscription.deleted (cancellation)."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    obj = {
        "id": subscription_id, "object": "subscription", "status": "canceled",
        "cancel_at_period_end": False, "current_period_end": period_end,
    }
    return _event(eid, "customer.subscription.deleted", obj), eid


def invoice_payment_failed_event(
    *, subscription_id: str, invoice_id: str, event_id: str | None = None,
) -> tuple[bytes, str]:
    """A synthetic invoice.payment_failed (a failed renewal). invoice_id is fixed so two failed events for
    the SAME invoice (Stripe dunning) prove the informational row is idempotent on the invoice."""
    eid = event_id or f"evt_{uuid.uuid4().hex}"
    obj = {"id": invoice_id, "object": "invoice", "subscription": subscription_id}
    return _event(eid, "invoice.payment_failed", obj), eid


def _event(event_id: str, event_type: str, obj: dict) -> bytes:
    return json.dumps({
        "id": event_id, "object": "event", "type": event_type,
        "created": int(time.time()), "data": {"object": obj},
    }).encode()
