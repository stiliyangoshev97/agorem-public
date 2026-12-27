"""Account business logic: the signed-in user's summary. No HTTP, no commit."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from app.config import get_settings
from app.core import stripe_client
from app.core.sanitize import sanitize_text
from app.db.models.credit import Subscription
from app.db.models.user import User
from app.features.auth import auth_emails
from app.features.auth.auth_repository import AuthRepository

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


@dataclass(frozen=True)
class AccountSummary:
    user: User
    credits_balance: int        # purchased + free taste (persists)
    allowance_credits: int      # subscription monthly allowance (resets)
    allowance_period_end: object | None
    spendable_credits: int
    subscription: Subscription | None
    agreements_count: int
    profile_complete: bool      # has a name AND a recorded consent; else the profile modal opens


@dataclass(frozen=True)
class UsedProductData:
    slug: str
    title: str
    what: str
    who: str
    cost_credits: int
    active: bool
    last_used_at: datetime
    run_count: int


class AccountService:
    def __init__(self, repository: AuthRepository) -> None:
        self._repo = repository

    async def me(self, user: User) -> AccountSummary:
        wallet = await self._repo.get_wallet_row(user.id)
        subscription = await self._repo.get_subscription(user.id)
        agreements_count = await self._repo.get_agreements_count(user.id)
        allowance = wallet.allowance_credits if wallet else 0
        purchased = wallet.credits_balance if wallet else 0
        return AccountSummary(
            user=user,
            credits_balance=purchased,
            allowance_credits=allowance,
            allowance_period_end=wallet.allowance_period_end if wallet else None,
            spendable_credits=allowance + purchased,
            subscription=subscription,
            agreements_count=agreements_count,
            profile_complete=bool(user.name and user.name.strip()) and user.terms_accepted_at is not None,
        )

    async def update_profile(
        self,
        user: User,
        *,
        name: str | None = None,
        marketing_opt_in: bool | None = None,
        terms_accepted: bool | None = None,
    ) -> User:
        """Edit the profile (settings) or complete it (the modal). Only provided fields change. Consent is
        recorded (with the server's current terms version) the first time terms_accepted is true; it is
        never un-set. The name is sanitised."""
        if name is not None:
            cleaned = sanitize_text(name).strip()
            user.name = cleaned or None
        if marketing_opt_in is not None:
            if marketing_opt_in and not user.marketing_opt_in:
                user.marketing_opt_in_at = _now()
            user.marketing_opt_in = marketing_opt_in
        if terms_accepted and user.terms_accepted_at is None:
            user.terms_accepted_at = _now()
            user.terms_version = get_settings().terms_version
        await self._repo.flush()
        return user

    async def delete_account(self, user: User) -> None:
        """Right to erasure. Cancel any live subscription in Stripe (best-effort; the local cancel +
        anonymisation happen atomically in the repository), then erase the personal data. Financial records
        and signed agreements are retained, de-identified, because accounting and eIDAS law require it.

        "Live" is any status that is not already canceled (active, past_due, incomplete). A past_due
        subscription is still alive in Stripe's dunning retry, so a status=="active" guard would leave it
        retrying the card after the account is gone."""
        recipient = user.email  # captured before erase_account tombstones it, for the confirmation email
        sub = await self._repo.get_subscription(user.id)
        if sub is not None and sub.stripe_subscription_id and sub.status != "canceled":
            try:
                await stripe_client.cancel_subscription_now(subscription_id=sub.stripe_subscription_id)
            except Exception:  # noqa: BLE001 — best-effort; the local cancel still applies
                logger.warning("Stripe cancel failed during account deletion for %s", user.id)
        tombstone = f"deleted+{user.id.hex}@deleted.invalid"
        await self._repo.erase_account(user, tombstone_email=tombstone)
        try:
            await auth_emails.send_account_deleted_email(to=recipient)
        except Exception:  # noqa: BLE001 — best-effort; a mail hiccup never fails the erasure
            logger.warning("account-deleted email failed for %s", user.id)

    async def my_products(
        self, user: User, *, limit: int, offset: int
    ) -> tuple[list[UsedProductData], bool]:
        """One page of the products this owner has successfully used, most recently used first, plus
        whether more remain.

        Usage is read across every usage source in the repository; here each used slug is enriched from
        the product registry. A used slug with no registry row is dropped. The distinct used-product count
        is bounded by the catalogue size (one grouped row per product), so the page is sliced in Python
        rather than with per-page SQL on the union.
        """
        used = await self._repo.list_used_products(user.id)
        if not used:
            return [], False
        registry = {
            product.slug: product
            for product in await self._repo.get_products_by_slugs([slug for slug, _, _ in used])
        }
        enriched: list[UsedProductData] = []
        for slug, run_count, last_used_at in used:
            product = registry.get(slug)
            if product is None:
                continue
            content = product.content or {}
            localized = content.get("en") or {}
            pricing = product.pricing or {}
            cost = int(pricing.get("credits", 0)) if isinstance(pricing, dict) else 0
            enriched.append(
                UsedProductData(
                    slug=slug,
                    title=str(localized.get("title") or slug),
                    what=str(localized.get("what") or ""),
                    who=str(localized.get("who") or ""),
                    cost_credits=cost,
                    active=bool(product.is_active),
                    last_used_at=last_used_at,
                    run_count=run_count,
                )
            )
        has_more = len(enriched) > offset + limit
        return enriched[offset : offset + limit], has_more
