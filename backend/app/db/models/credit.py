"""Credits & wallet: the abstract-credit wallet, its append-only ledger, and webhook idempotency.

The wallet stores `credits_balance` (integer credits, never negative) as a fast-read cache that
always equals SUM(credit_transactions.credits_delta). Money exists only as accounting metadata
(`amount_cents`) on top-up/refund rows. `stripe_events` dedupes Stripe's at-least-once webhooks.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class Wallet(UUIDMixin, TimestampMixin, Base):
    """Two credit buckets: `credits_balance` (purchased + free taste, persists) and `allowance_credits`
    (the subscription's monthly grant, resets each period). Spendable = the sum. Spend draws allowance-first."""

    __tablename__ = "wallets"
    __table_args__ = (
        CheckConstraint("credits_balance >= 0", name="wallets_credits_balance_non_negative"),
        CheckConstraint("allowance_credits >= 0", name="wallets_allowance_credits_non_negative"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    credits_balance: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    allowance_credits: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    allowance_period_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    free_pass_granted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )


class Subscription(UUIDMixin, TimestampMixin, Base):
    """A user's Stripe recurring plan. One per user. The webhook keeps `status` + `current_period_end`
    in sync; each paid period the wallet's allowance is reset to `plan_credits`."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(
            "status in ('active','past_due','canceled','incomplete')", name="subscriptions_status_valid"
        ),
        CheckConstraint("interval in ('monthly','annual')", name="subscriptions_interval_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    interval: Mapped[str] = mapped_column(Text, nullable=False, default="monthly", server_default=text("'monthly'"))
    plan_credits: Mapped[int] = mapped_column(Integer, nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )


class CreditTransaction(UUIDMixin, Base):
    """One append-only ledger row per movement. Never updated or deleted; corrections are new rows."""

    __tablename__ = "credit_transactions"
    __table_args__ = (
        CheckConstraint(
            "kind in ('topup','spend','refund','adjustment','free_pass',"
            "'subscription_started','subscription_renewed','subscription_canceled','subscription_payment_failed')",
            name="credit_transactions_kind_valid",
        ),
        CheckConstraint(
            "bucket in ('purchased','allowance')", name="credit_transactions_bucket_valid"
        ),
        CheckConstraint(
            "interval is null or interval in ('monthly','annual')",
            name="credit_transactions_interval_valid",
        ),
        CheckConstraint(
            "balance_after_credits >= 0", name="credit_transactions_balance_after_non_negative"
        ),
        UniqueConstraint("idempotency_key", name="uq_credit_transactions_idempotency_key"),
        Index("ix_credit_transactions_wallet_created", "wallet_id", "created_at"),
        # Second idempotency layer: one paid top-up credits exactly once even across two events.
        Index(
            "uq_credit_transactions_topup_payment_intent",
            "stripe_payment_intent_id",
            unique=True,
            postgresql_where=text("kind = 'topup'"),
        ),
    )

    wallet_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # 'subscription_payment_failed' is 27 chars
    bucket: Mapped[str] = mapped_column(
        String(16), nullable=False, default="purchased", server_default="purchased"
    )
    credits_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after_credits: Mapped[int] = mapped_column(Integer, nullable=False)  # resulting SPENDABLE total
    amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interval: Mapped[str | None] = mapped_column(Text, nullable=True)  # set on subscription_* rows: monthly | annual
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    stripe_event_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    product_run_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    product_slug: Mapped[str | None] = mapped_column(Text, nullable=True)  # set on spend: the product paid for
    reverses_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("credit_transactions.id"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StripeEvent(UUIDMixin, Base):
    """Webhook idempotency: a UNIQUE row per Stripe `event.id`, inserted inside the crediting tx."""

    __tablename__ = "stripe_events"

    stripe_event_id: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
