"""Pydantic request/response models for the Credits & Wallet feature.

Everything the client sees is in CREDITS; euro (`amount_cents`) appears only on packs (point of purchase)
and on top-up/refund ledger rows (the recorded accounting figure).
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

# pack_id is a short opaque preset key (e.g. "p5"); the server resolves it, the client never sets amounts.
PackId = Field(min_length=1, max_length=32)


class SubscriptionOut(BaseModel):
    """The user's plan, as the account view needs it. None when there has never been a subscription."""

    status: str
    interval: str = "monthly"  # 'monthly' | 'annual'
    plan_credits: int = Field(ge=0)
    price_cents: int = Field(ge=0)
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False


class WalletResponse(BaseModel):
    """The hybrid wallet: the resetting allowance + the persistent purchased balance + the plan."""

    credits_balance: int = Field(ge=0)            # purchased + free taste (persists)
    allowance_credits: int = Field(ge=0)          # monthly subscription allowance (resets)
    allowance_period_end: datetime | None = None  # when the allowance resets
    spendable_credits: int = Field(ge=0)          # allowance + purchased (the held total, shown even when frozen)
    usable_credits: int = Field(ge=0)             # Model C: spendable while the subscription grants spend, else 0 (frozen)
    subscription: SubscriptionOut | None = None


class CreditPack(BaseModel):
    pack_id: str
    amount_cents: int = Field(ge=0)
    credits: int = Field(ge=0)
    label: str


class PacksResponse(BaseModel):
    packs: list[CreditPack]
    credit_eur_rate: int = Field(ge=1)  # integer euro-cents per credit
    topup_min_cents: int = Field(ge=1)  # custom-amount bounds (operator-set; the UI ranges the input)
    topup_max_cents: int = Field(ge=1)
    subscription_price_cents: int = Field(ge=0)        # the monthly recurring plan price
    subscription_allowance_credits: int = Field(ge=0)  # the monthly allowance the plan grants
    subscription_annual_price_cents: int = Field(ge=0)        # the annual plan price (three months free)
    subscription_annual_allowance_credits: int = Field(ge=0)  # the annual allowance (a yearly pool)


class SubscribeRequest(BaseModel):
    """Which plan to subscribe to. Defaults to monthly; the server never trusts a client-set price."""

    model_config = ConfigDict(extra="forbid")

    interval: str = Field(default="monthly", pattern="^(monthly|annual)$")


class SubscribeResponse(BaseModel):
    checkout_url: str


class PortalResponse(BaseModel):
    portal_url: str


class TopupRequest(BaseModel):
    """Exactly one of pack_id / amount_cents. The server computes the credits; the client never sets them."""

    model_config = ConfigDict(extra="forbid")

    pack_id: str | None = Field(default=None, min_length=1, max_length=32)
    amount_cents: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _exactly_one(self) -> TopupRequest:
        if (self.pack_id is None) == (self.amount_cents is None):
            raise ValueError("Provide exactly one of pack_id or amount_cents")
        return self


class TopupResponse(BaseModel):
    checkout_url: str


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: str
    bucket: str
    credits_delta: int
    balance_after_credits: int
    amount_cents: int | None = None
    interval: str | None = None        # set on subscription_* rows: 'monthly' | 'annual'
    created_at: datetime
    product_slug: str | None = None    # set on spend: which product was paid for
    product_title: str | None = None  # the product's display name, localized to the request (enriched on read)


class TransactionsResponse(BaseModel):
    transactions: list[TransactionOut]
    has_more: bool = False


class WebhookResponse(BaseModel):
    received: bool = True
