"""DB access for credits & wallet. Flush, never commit (the request boundary owns the transaction).

Balance mutations go through a guarded UPDATE (`WHERE credits_balance + :delta >= 0`) so the 0 floor
is enforced atomically at the database; the FOR UPDATE lock serialises the balance_after snapshot.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.app_settings import AppSetting
from app.db.models.credit import CreditTransaction, StripeEvent, Subscription, Wallet
from app.db.models.product import Product
from app.db.models.user import User


class CreditsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def savepoint(self):
        """A nested transaction (SAVEPOINT) so a unique-violation rolls back only the crediting block."""
        return self._session.begin_nested()

    # ── settings (this feature reads only its own keys; admin owns writes) ──
    async def get_setting(self, key: str) -> Any | None:
        return await self._session.scalar(select(AppSetting.value).where(AppSetting.key == key))

    async def get_user(self, user_id: uuid.UUID) -> User | None:
        """The shared user record (email + name), for addressing a lifecycle email. Read-only."""
        return await self._session.scalar(select(User).where(User.id == user_id))

    # ── wallet ──
    async def get_wallet_by_user(self, user_id: uuid.UUID) -> Wallet | None:
        return await self._session.scalar(select(Wallet).where(Wallet.user_id == user_id))

    async def get_wallet(self, wallet_id: uuid.UUID) -> Wallet | None:
        return await self._session.scalar(select(Wallet).where(Wallet.id == wallet_id))

    async def get_or_create_wallet(self, user_id: uuid.UUID) -> Wallet:
        """Lazily materialise a wallet. INSERT ... ON CONFLICT DO NOTHING avoids a check-then-insert race."""
        await self._session.execute(
            pg_insert(Wallet)
            .values(id=uuid.uuid4(), user_id=user_id, credits_balance=0)
            .on_conflict_do_nothing(index_elements=[Wallet.user_id])
        )
        await self._session.flush()
        wallet = await self.get_wallet_by_user(user_id)
        assert wallet is not None  # just inserted or already present
        return wallet

    async def lock_wallet(self, wallet_id: uuid.UUID) -> Wallet | None:
        """Row-locked read (FOR UPDATE) so concurrent credit/spend serialise on this wallet."""
        return await self._session.scalar(
            select(Wallet).where(Wallet.id == wallet_id).with_for_update()
        )

    async def apply_deltas_guarded(
        self, wallet_id: uuid.UUID, *, allowance_delta: int, purchased_delta: int
    ) -> int:
        """Atomically move both buckets, refusing to take either below 0. Returns affected row count."""
        result = await self._session.execute(
            update(Wallet)
            .where(
                Wallet.id == wallet_id,
                Wallet.allowance_credits + allowance_delta >= 0,
                Wallet.credits_balance + purchased_delta >= 0,
            )
            .values(
                allowance_credits=Wallet.allowance_credits + allowance_delta,
                credits_balance=Wallet.credits_balance + purchased_delta,
            )
        )
        return result.rowcount or 0

    async def set_allowance_period_end(self, wallet_id: uuid.UUID, period_end: datetime | None) -> None:
        await self._session.execute(
            update(Wallet).where(Wallet.id == wallet_id).values(allowance_period_end=period_end)
        )

    async def mark_free_pass_granted(self, wallet_id: uuid.UUID) -> None:
        await self._session.execute(
            update(Wallet).where(Wallet.id == wallet_id).values(free_pass_granted=True)
        )

    # ── ledger ──
    async def add_transaction(
        self,
        *,
        wallet_id: uuid.UUID,
        kind: str,
        credits_delta: int,
        balance_after_credits: int,
        bucket: str = "purchased",
        amount_cents: int | None = None,
        interval: str | None = None,
        stripe_payment_intent_id: str | None = None,
        stripe_event_id: str | None = None,
        product_run_id: uuid.UUID | None = None,
        product_slug: str | None = None,
        reverses_transaction_id: uuid.UUID | None = None,
        idempotency_key: str | None = None,
        description: str | None = None,
    ) -> CreditTransaction:
        """Append a ledger row and flush (so a unique violation surfaces inside the caller's savepoint)."""
        tx = CreditTransaction(
            wallet_id=wallet_id,
            kind=kind,
            bucket=bucket,
            credits_delta=credits_delta,
            balance_after_credits=balance_after_credits,
            amount_cents=amount_cents,
            interval=interval,
            stripe_payment_intent_id=stripe_payment_intent_id,
            stripe_event_id=stripe_event_id,
            product_run_id=product_run_id,
            product_slug=product_slug,
            reverses_transaction_id=reverses_transaction_id,
            idempotency_key=idempotency_key,
            description=description,
        )
        self._session.add(tx)
        await self._session.flush()
        return tx

    async def get_transaction(self, transaction_id: uuid.UUID) -> CreditTransaction | None:
        return await self._session.scalar(
            select(CreditTransaction).where(CreditTransaction.id == transaction_id)
        )

    async def get_transaction_by_idempotency_key(self, key: str) -> CreditTransaction | None:
        return await self._session.scalar(
            select(CreditTransaction).where(CreditTransaction.idempotency_key == key)
        )

    async def list_transactions(
        self, wallet_id: uuid.UUID, *, limit: int, offset: int = 0
    ) -> list[CreditTransaction]:
        return list(
            await self._session.scalars(
                select(CreditTransaction)
                .where(CreditTransaction.wallet_id == wallet_id)
                .order_by(CreditTransaction.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )

    async def get_products_content_by_slugs(self, slugs: set[str]) -> dict[str, dict]:
        """Localized-content blobs for a set of product slugs, to name spends in the ledger. Cross-feature
        read of the shared products registry (kept here to avoid a credits->products layering cycle)."""
        if not slugs:
            return {}
        rows = await self._session.execute(
            select(Product.slug, Product.content).where(Product.slug.in_(slugs))
        )
        return {slug: content for slug, content in rows.all()}

    async def sum_refunded_credits(self, original_transaction_id: uuid.UUID) -> int:
        """Credits already reversed against a top-up (positive), so a refund can't exceed the remainder."""
        reversed_delta = await self._session.scalar(
            select(func.coalesce(func.sum(CreditTransaction.credits_delta), 0)).where(
                CreditTransaction.reverses_transaction_id == original_transaction_id,
                CreditTransaction.kind == "refund",
            )
        )
        return -int(reversed_delta or 0)  # refund deltas are negative; return the positive amount refunded

    async def sum_credits_delta(self, wallet_id: uuid.UUID) -> int:
        return int(
            await self._session.scalar(
                select(func.coalesce(func.sum(CreditTransaction.credits_delta), 0)).where(
                    CreditTransaction.wallet_id == wallet_id
                )
            )
            or 0
        )

    # ── webhook idempotency ──
    async def add_stripe_event(self, *, stripe_event_id: str, type: str) -> StripeEvent:
        """Insert the dedupe row and flush; a duplicate event.id raises IntegrityError (caught by caller)."""
        event = StripeEvent(stripe_event_id=stripe_event_id, type=type)
        self._session.add(event)
        await self._session.flush()
        return event

    # ── subscriptions ──
    async def get_subscription_by_user(self, user_id: uuid.UUID) -> Subscription | None:
        return await self._session.scalar(
            select(Subscription).where(Subscription.user_id == user_id)
        )

    async def get_subscription_by_stripe_id(self, stripe_subscription_id: str) -> Subscription | None:
        return await self._session.scalar(
            select(Subscription).where(Subscription.stripe_subscription_id == stripe_subscription_id)
        )

    async def upsert_subscription(
        self,
        *,
        user_id: uuid.UUID,
        stripe_customer_id: str | None,
        stripe_subscription_id: str | None,
        status: str,
        interval: str,
        plan_credits: int,
        price_cents: int,
        current_period_end: datetime | None,
        cancel_at_period_end: bool,
    ) -> Subscription:
        """Insert or update the user's single subscription row (one per user). Flush; the caller commits."""
        values = dict(
            stripe_customer_id=stripe_customer_id,
            stripe_subscription_id=stripe_subscription_id,
            status=status,
            interval=interval,
            plan_credits=plan_credits,
            price_cents=price_cents,
            current_period_end=current_period_end,
            cancel_at_period_end=cancel_at_period_end,
        )
        await self._session.execute(
            pg_insert(Subscription)
            .values(id=uuid.uuid4(), user_id=user_id, **values)
            .on_conflict_do_update(index_elements=[Subscription.user_id], set_=values)
        )
        await self._session.flush()
        sub = await self.get_subscription_by_user(user_id)
        assert sub is not None
        return sub

    async def update_subscription_state(
        self,
        stripe_subscription_id: str,
        *,
        status: str,
        cancel_at_period_end: bool,
        current_period_end: datetime | None = None,
        interval: str | None = None,
        plan_credits: int | None = None,
        price_cents: int | None = None,
    ) -> Subscription | None:
        """Patch status / cancel flag / period end on an existing subscription (by Stripe id). The plan
        fields (interval, plan_credits, price_cents) are patched only when given, for a portal plan switch."""
        values: dict[str, Any] = {"status": status, "cancel_at_period_end": cancel_at_period_end}
        if current_period_end is not None:
            values["current_period_end"] = current_period_end
        if interval is not None:
            values["interval"] = interval
        if plan_credits is not None:
            values["plan_credits"] = plan_credits
        if price_cents is not None:
            values["price_cents"] = price_cents
        await self._session.execute(
            update(Subscription)
            .where(Subscription.stripe_subscription_id == stripe_subscription_id)
            .values(**values)
        )
        await self._session.flush()
        return await self.get_subscription_by_stripe_id(stripe_subscription_id)
