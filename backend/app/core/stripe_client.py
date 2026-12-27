"""Stripe wrapper: Checkout for credit packs + subscriptions, the billing portal, immediate cancellation, and webhook verification over the RAW body."""

from __future__ import annotations

import logging

from app.config import get_settings
from app.core.exceptions import BadRequestException

logger = logging.getLogger(__name__)


def _stripe():
    import stripe  # lazy import so the app boots without the key configured

    stripe.api_key = get_settings().stripe_secret_key
    return stripe


async def create_checkout_session(
    *,
    amount_cents: int,
    currency: str,
    success_url: str,
    cancel_url: str,
    metadata: dict[str, str],
    idempotency_key: str | None = None,
) -> str:
    """Create a one-time Checkout Session and return its hosted URL. Crediting happens via the webhook only."""
    import asyncio

    def _create() -> str:
        stripe = _stripe()
        session = stripe.checkout.Session.create(
            mode="payment",
            line_items=[{
                "price_data": {
                    "currency": currency,
                    "product_data": {"name": "Agorem credits"},
                    "unit_amount": amount_cents,
                },
                "quantity": 1,
            }],
            success_url=success_url,
            cancel_url=cancel_url,
            metadata=metadata,
            payment_intent_data={"metadata": metadata},  # mirror onto the PI so any rail sees it
            idempotency_key=idempotency_key,
        )
        return session.url

    return await asyncio.to_thread(_create)


async def create_subscription_checkout(
    *,
    price_id: str,
    success_url: str,
    cancel_url: str,
    metadata: dict[str, str],
    idempotency_key: str | None = None,
) -> str:
    """Create a recurring (mode=subscription) Checkout Session and return its hosted URL.

    The allowance is granted by the webhook (checkout.session.completed / invoice.paid), never the redirect.
    `metadata` rides on both the session and the subscription so the webhook can map the user either way.
    """
    import asyncio

    def _create() -> str:
        stripe = _stripe()
        session = stripe.checkout.Session.create(
            mode="subscription",
            line_items=[{"price": price_id, "quantity": 1}],
            success_url=success_url,
            cancel_url=cancel_url,
            metadata=metadata,
            subscription_data={"metadata": metadata},
            idempotency_key=idempotency_key,
        )
        return session.url

    return await asyncio.to_thread(_create)


async def create_billing_portal_session(*, customer_id: str, return_url: str) -> str:
    """Create a Stripe hosted Billing Portal session (manage card / invoices / cancel) and return its URL."""
    import asyncio

    def _create() -> str:
        stripe = _stripe()
        session = stripe.billing_portal.Session.create(customer=customer_id, return_url=return_url)
        return session.url

    return await asyncio.to_thread(_create)


async def cancel_subscription_now(*, subscription_id: str) -> None:
    """Cancel a subscription immediately (operator account takedown): ends it now and stops all future
    invoices, with no proration or refund by default. Stripe then fires customer.subscription.deleted,
    which the existing webhook already syncs to status='canceled'."""
    import asyncio

    def _do() -> None:
        _stripe().Subscription.cancel(subscription_id)

    return await asyncio.to_thread(_do)


def verify_webhook(payload: bytes, sig_header: str | None):
    """Verify a Stripe webhook signature over the RAW body and return the event. Raises 400 on failure."""
    stripe = _stripe()
    secret = get_settings().stripe_webhook_secret
    try:
        return stripe.Webhook.construct_event(payload, sig_header, secret)
    except (ValueError, stripe.error.SignatureVerificationError) as exc:  # type: ignore[attr-defined]
        logger.warning("Stripe webhook verification failed: %s", exc)
        raise BadRequestException("Invalid webhook signature")
