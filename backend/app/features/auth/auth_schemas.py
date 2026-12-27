"""Pydantic v2 request/response models for auth + account (every field capped; extra forbidden)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

Name = Annotated[str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)]
OtpCode = Annotated[str, StringConstraints(min_length=6, max_length=6, pattern=r"^\d{6}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginRequest(_Strict):
    email: EmailStr
    # Turnstile gates the code email (action login_request). Null in dev / bypassed when no secret key.
    turnstile_token: str | None = Field(default=None, max_length=4096)


class LoginVerify(_Strict):
    email: EmailStr
    code: OtpCode
    # Required only when creating a brand-new account; the server returns needs_name first for those.
    name: Name | None = None
    # Consent is captured with the name on the registration step (a brand-new account). The server
    # requires terms_accepted=true before creating an account; marketing is a separate, default-off opt-in.
    terms_accepted: bool = False
    marketing_opt_in: bool = False


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str | None = None
    email: str
    created_at: datetime
    is_active: bool = True  # false ⇒ operator-deactivated; the account page shows a calm banner
    marketing_opt_in: bool = False  # opt-in to product news (default off); editable in account settings


class LoginVerifyResponse(BaseModel):
    """needs_name=true means a valid code for a NEW email: the UI collects a name then re-verifies.
    Otherwise user + token are set; the SPA stores the token and sends it as `Authorization: Bearer`."""

    needs_name: bool
    user: UserResponse | None = None
    token: str | None = None


class SubscriptionSummary(BaseModel):
    status: str
    plan_credits: int = Field(ge=0)
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False


class WalletSummary(BaseModel):
    credits_balance: int = Field(ge=0)            # purchased + free taste (persists)
    allowance_credits: int = Field(default=0, ge=0)  # subscription monthly allowance (resets)
    allowance_period_end: datetime | None = None
    spendable_credits: int = Field(default=0, ge=0)
    subscription: SubscriptionSummary | None = None


class MeResponse(BaseModel):
    user: UserResponse
    wallet: WalletSummary
    agreements_count: int = Field(ge=0)
    # False ⇒ the account is missing a name or a recorded consent; the frontend opens the
    # profile-completion modal until it is true (covers diagnostic-born and pre-consent accounts).
    profile_complete: bool = True


class ProfileUpdateRequest(_Strict):
    """Edit the profile (account settings) or complete it (the modal). Every field optional; only the
    ones present are changed. terms_accepted records consent (with the server's current version) if it is
    not yet on file; it is never un-set."""

    name: Name | None = None
    marketing_opt_in: bool | None = None
    terms_accepted: bool | None = None


class UsedProduct(BaseModel):
    """One product the signed-in owner has successfully used at least once (My Products)."""

    slug: str
    title: str
    what: str
    who: str
    cost_credits: int = Field(ge=0)
    active: bool
    last_used_at: datetime
    run_count: int = Field(ge=1)


class AccountProductsResponse(BaseModel):
    products: list[UsedProduct]
    has_more: bool = False
