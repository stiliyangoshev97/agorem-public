"""HTTP mapping for Credits & Wallet: drive the service, shape responses, verify the Stripe webhook."""

from __future__ import annotations

import json
import uuid

from app.core import stripe_client
from app.features.credits.credits_schemas import (
    CreditPack,
    PacksResponse,
    PortalResponse,
    SubscribeResponse,
    SubscriptionOut,
    TopupResponse,
    TransactionOut,
    TransactionsResponse,
    WalletResponse,
    WebhookResponse,
)
from app.features.credits.credits_service import CreditsService, grants_spend


class CreditsController:
    def __init__(self, service: CreditsService) -> None:
        self._service = service

    async def wallet(self, user_id: uuid.UUID) -> WalletResponse:
        wallet, subscription = await self._service.get_wallet_state(user_id)
        allowance = wallet.allowance_credits if wallet else 0
        purchased = wallet.credits_balance if wallet else 0
        spendable = allowance + purchased
        return WalletResponse(
            credits_balance=purchased,
            allowance_credits=allowance,
            allowance_period_end=wallet.allowance_period_end if wallet else None,
            spendable_credits=spendable,
            # Model C: the held total stays visible (spendable), but it is only usable while the
            # subscription grants spend; otherwise it is frozen (usable_credits = 0).
            usable_credits=spendable if grants_spend(subscription) else 0,
            subscription=SubscriptionOut.model_validate(subscription, from_attributes=True)
            if subscription is not None else None,
        )

    async def packs(self) -> PacksResponse:
        data = await self._service.list_packs()
        valid = [CreditPack.model_validate(p) for p in data["packs"]]  # malformed seeds fail loudly
        return PacksResponse(
            packs=valid,
            credit_eur_rate=data["credit_eur_rate"],
            topup_min_cents=data["topup_min_cents"],
            topup_max_cents=data["topup_max_cents"],
            subscription_price_cents=data["subscription_price_cents"],
            subscription_allowance_credits=data["subscription_allowance_credits"],
            subscription_annual_price_cents=data["subscription_annual_price_cents"],
            subscription_annual_allowance_credits=data["subscription_annual_allowance_credits"],
        )

    async def subscribe(
        self, user_id: uuid.UUID, interval: str = "monthly"
    ) -> SubscribeResponse:
        return SubscribeResponse(
            checkout_url=await self._service.create_subscription_checkout(user_id, interval=interval)
        )

    async def portal(self, user_id: uuid.UUID) -> PortalResponse:
        return PortalResponse(portal_url=await self._service.create_billing_portal(user_id))

    async def topup(
        self, user_id: uuid.UUID, *, pack_id: str | None = None, amount_cents: int | None = None,
    ) -> TopupResponse:
        url = await self._service.create_topup(user_id, pack_id=pack_id, amount_cents=amount_cents)
        return TopupResponse(checkout_url=url)

    async def transactions(
        self, user_id: uuid.UUID, *, limit: int, offset: int
    ) -> TransactionsResponse:
        rows, has_more, titles = await self._service.list_transactions(
            user_id, limit=limit, offset=offset
        )
        return TransactionsResponse(
            transactions=[
                TransactionOut(
                    kind=r.kind,
                    bucket=r.bucket,
                    credits_delta=r.credits_delta,
                    balance_after_credits=r.balance_after_credits,
                    amount_cents=r.amount_cents,
                    interval=r.interval,
                    created_at=r.created_at,
                    product_slug=r.product_slug,
                    product_title=titles.get(r.product_slug) if r.product_slug else None,
                )
                for r in rows
            ],
            has_more=has_more,
        )

    async def handle_webhook(self, payload: bytes, sig_header: str | None) -> WebhookResponse:
        """Verify the signature over the RAW body (raises 400 on failure), then dispatch idempotently.

        verify_webhook both checks the HMAC and parses the JSON; we then read the already-verified bytes
        as a plain dict so the service never depends on the Stripe SDK's object type.
        """
        stripe_client.verify_webhook(payload, sig_header)
        event = json.loads(payload)
        await self._service.handle_webhook_event(event)
        return WebhookResponse(received=True)
