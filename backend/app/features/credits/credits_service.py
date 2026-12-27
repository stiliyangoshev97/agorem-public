"""Plans, credits & usage: the hybrid model (free taste + subscription allowance + overage credits).

Two buckets on the wallet: `allowance_credits` (the subscription's monthly grant, RESETS each period) and
`credits_balance` (purchased + the one-time free taste, persists). Spendable = their sum; spend draws
ALLOWANCE-FIRST. Money invariants (see SPEC Feature: Plans, Credits & Usage):
  * Abstract integer credits; both buckets never negative; no floats.
  * Crediting / allowance grants happen ONLY from a signature-verified, deduped webhook.
  * Every balance move is one short transaction: FOR UPDATE lock -> guarded UPDATE -> append ledger.
  * Webhook idempotency: UNIQUE stripe_events.stripe_event_id (inserted first in the crediting savepoint),
    plus the partial UNIQUE on a top-up's payment_intent. A violation rolls back to a clean 200.
  * spend is idempotent on `idempotency_key`. The ledger is append-only; corrections are new rows.
  * The ledger reconciles to the TOTAL spendable (SUM(credits_delta) == allowance_credits + credits_balance).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.core import stripe_client
from app.core.exceptions import (
    ConflictException,
    NotFoundException,
    PaymentException,
    ValidationException,
)
from app.db.models.credit import CreditTransaction, Subscription, Wallet
from app.features.credits import credits_emails
from app.features.credits.credits_repository import CreditsRepository

logger = logging.getLogger(__name__)

# A one-time-payment (top-up) success signal. Subscription/invoice events are dispatched separately.
_TOPUP_EVENT_TYPES = {"checkout.session.completed", "checkout.session.async_payment_succeeded"}

_DEFAULT_TOPUP_MIN_CENTS = 500  # €5
_DEFAULT_TOPUP_MAX_CENTS = 100_000  # €1000
_DEFAULT_SUBSCRIPTION_PRICE_CENTS = 999      # €9.99 monthly
_DEFAULT_SUBSCRIPTION_ALLOWANCE = 1200       # monthly allowance the plan grants (matches the live seed, migration 0027)
_DEFAULT_FREE_PASS_CREDITS = 80              # one-time free taste on registration
_VALID_INTERVALS = ("monthly", "annual")     # the annual plan is three months free (9x), allowance a yearly pool (12x)


class _FloorBreach(Exception):
    """Internal: a balance move would take a bucket below 0. Callers translate to a domain error."""


class _Frozen(Exception):
    """Internal (Model C): the wallet holds credits but no subscription grants spend, so they are frozen.

    Callers translate to a 402 ``subscription_inactive`` so the frontend routes the owner to subscribe."""


def grants_spend(subscription: object | None) -> bool:
    """Model C: spending any credit requires the subscription to grant access.

    A user with NO subscription row has never subscribed, so the balance is the one-time free taste, which
    is deliberately usable (the pre-subscription trial). An ``active`` or ``past_due`` (dunning, deliberately
    "not cut off") subscription grants spend. ``canceled``/``incomplete`` freezes the held credits: they are
    preserved, never destroyed, and become spendable again the moment the owner resubscribes."""
    return subscription is None or getattr(subscription, "status", None) in ("active", "past_due")


def _epoch_to_dt(ts: object) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc) if ts else None  # type: ignore[arg-type]
    except (TypeError, ValueError, OSError):
        return None


def _map_stripe_status(stripe_status: str | None) -> str:
    """Map Stripe's subscription status to our four-state enum."""
    return {
        "active": "active",
        "trialing": "active",
        "past_due": "past_due",
        "unpaid": "past_due",
        "canceled": "canceled",
        "incomplete_expired": "canceled",
        "incomplete": "incomplete",
    }.get(stripe_status or "", "incomplete")


def _invoice_period_end(invoice: dict) -> datetime | None:
    try:
        return _epoch_to_dt(invoice["lines"]["data"][0]["period"]["end"])
    except (KeyError, IndexError, TypeError):
        return _epoch_to_dt(invoice.get("period_end"))


def _subscription_period_end(sub_obj: dict) -> datetime | None:
    """The renewal date. On Stripe's Basil API (2025-03-31+) `current_period_end` moved off the top-level
    Subscription onto each item, so read the item first and fall back to the legacy top-level field."""
    try:
        return _epoch_to_dt(sub_obj["items"]["data"][0]["current_period_end"])
    except (KeyError, IndexError, TypeError):
        return _epoch_to_dt(sub_obj.get("current_period_end"))


def _subscription_price_id(sub_obj: dict) -> str | None:
    """The current price id on a Stripe subscription object's first line item (None if absent)."""
    try:
        price = sub_obj["items"]["data"][0]["price"]
        return price["id"] if isinstance(price, dict) else price
    except (KeyError, IndexError, TypeError):
        return None


class CreditsService:
    def __init__(self, repository: CreditsRepository) -> None:
        self._repo = repository

    # ── settings reads ──
    async def _int_setting(self, key: str, default: int) -> int:
        value = await self._repo.get_setting(key)
        try:
            return int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return default

    async def _rate(self) -> int:
        return await self._int_setting("credit_eur_rate", 1)

    async def _topup_bounds(self) -> tuple[int, int]:
        return (
            await self._int_setting("credit_topup_min_cents", _DEFAULT_TOPUP_MIN_CENTS),
            await self._int_setting("credit_topup_max_cents", _DEFAULT_TOPUP_MAX_CENTS),
        )

    async def _subscription_price_cents(self) -> int:
        return await self._int_setting("subscription_price_cents", _DEFAULT_SUBSCRIPTION_PRICE_CENTS)

    async def _subscription_allowance(self) -> int:
        return await self._int_setting("subscription_allowance_credits", _DEFAULT_SUBSCRIPTION_ALLOWANCE)

    async def _subscription_annual_price_cents(self) -> int:
        """Annual plan price; defaults to 9x the monthly so the annual plan is exactly three months free."""
        return await self._int_setting(
            "subscription_annual_price_cents", 9 * await self._subscription_price_cents()
        )

    async def _subscription_annual_allowance(self) -> int:
        """Annual allowance pool; defaults to 12x the monthly (a yearly pool, reset once a year)."""
        return await self._int_setting(
            "subscription_annual_allowance_credits", 12 * await self._subscription_allowance()
        )

    async def _plan_for_interval(self, interval: str) -> tuple[int, int]:
        """(plan_credits, price_cents) for the interval: monthly allowance + price, or the annual pool + price."""
        if interval == "annual":
            return await self._subscription_annual_allowance(), await self._subscription_annual_price_cents()
        return await self._subscription_allowance(), await self._subscription_price_cents()

    async def _free_pass_credits(self) -> int:
        return await self._int_setting("free_pass_credits", _DEFAULT_FREE_PASS_CREDITS)

    # ── reads ──
    async def get_balance(self, user_id: uuid.UUID) -> int:
        """Total spendable = allowance + purchased."""
        wallet = await self._repo.get_wallet_by_user(user_id)
        return (wallet.allowance_credits + wallet.credits_balance) if wallet else 0

    async def get_wallet_state(self, user_id: uuid.UUID) -> tuple[Wallet | None, Subscription | None]:
        """Pure read for the account/wallet view (never grants the free taste, so it stays a clean GET)."""
        wallet = await self._repo.get_wallet_by_user(user_id)
        subscription = await self._repo.get_subscription_by_user(user_id)
        return wallet, subscription

    async def list_packs(self) -> dict:
        packs = await self._repo.get_setting("credit_packs") or []
        min_cents, max_cents = await self._topup_bounds()
        return {
            "packs": list(packs),
            "credit_eur_rate": await self._rate(),
            "topup_min_cents": min_cents,
            "topup_max_cents": max_cents,
            "subscription_price_cents": await self._subscription_price_cents(),
            "subscription_allowance_credits": await self._subscription_allowance(),
            "subscription_annual_price_cents": await self._subscription_annual_price_cents(),
            "subscription_annual_allowance_credits": await self._subscription_annual_allowance(),
        }

    async def list_transactions(
        self, user_id: uuid.UUID, *, limit: int = 5, offset: int = 0
    ) -> tuple[list[CreditTransaction], bool, dict[str, str]]:
        """One page of the ledger, newest first, whether more rows exist past it (the repository is asked
        for limit+1 so has_more needs no separate COUNT), and a {slug: title} map so the account
        can name each spend by the product it paid for."""
        wallet = await self._repo.get_wallet_by_user(user_id)
        if wallet is None:
            return [], False, {}
        rows = await self._repo.list_transactions(wallet.id, limit=limit + 1, offset=offset)
        page = rows[:limit]
        titles = await self._product_titles({r.product_slug for r in page if r.product_slug})
        return page, len(rows) > limit, titles

    async def _product_titles(self, slugs: set[str]) -> dict[str, str]:
        """Product display names for the slugs on this page (registry lookup)."""
        if not slugs:
            return {}
        contents = await self._repo.get_products_content_by_slugs(slugs)
        titles: dict[str, str] = {}
        for slug, content in contents.items():
            title = (content.get("en") or {}).get("title")
            if title:
                titles[slug] = title
        return titles

    # ── free taste (granted once, only at account creation: auth + diagnostic verify) ──
    async def ensure_free_pass(self, user_id: uuid.UUID) -> int:
        """Grant the one-time free taste into the purchased bucket, guarded by `free_pass_granted`.

        Returns the credits granted on this call (0 if the wallet already had its pass), so a caller (the
        welcome email) can state the figure. Idempotent and concurrency-safe (the flag is re-checked under
        a row lock). Called best-effort from the account-creation paths; never from spend/top-up/reads.
        """
        wallet = await self._repo.get_or_create_wallet(user_id)
        if wallet.free_pass_granted:
            return 0
        free = await self._free_pass_credits()
        granted = 0
        try:
            async with self._repo.savepoint():
                locked = await self._repo.lock_wallet(wallet.id)
                if locked is None or locked.free_pass_granted:
                    return 0
                allowance_before = locked.allowance_credits  # capture before the expiring UPDATE
                purchased_before = locked.credits_balance
                if free > 0:
                    rowcount = await self._repo.apply_deltas_guarded(
                        wallet.id, allowance_delta=0, purchased_delta=free
                    )
                    if rowcount == 1:
                        granted = free
                        await self._repo.add_transaction(
                            wallet_id=wallet.id,
                            kind="free_pass",
                            bucket="purchased",
                            credits_delta=free,
                            balance_after_credits=allowance_before + purchased_before + free,
                            description="free taste on registration",
                        )
                await self._repo.mark_free_pass_granted(wallet.id)
        except IntegrityError:
            logger.info("Free taste for %s already granted concurrently; no change.", user_id)
            return 0
        return granted

    # ── subscription (Stripe recurring) ──
    async def create_subscription_checkout(
        self, user_id: uuid.UUID, *, interval: str = "monthly"
    ) -> str:
        """Open a mode=subscription Checkout for the chosen interval's plan (monthly or annual). The interval
        is frozen into the Checkout metadata so the activation webhook grants the right allowance + price.
        409 if already active; 422 on an unknown interval."""
        if interval not in _VALID_INTERVALS:
            raise ValidationException("Unknown subscription interval", code="invalid_interval")
        sub = await self._repo.get_subscription_by_user(user_id)
        if sub is not None and sub.status == "active":
            raise ConflictException("You already have an active subscription", code="already_subscribed")
        settings = get_settings()
        price_id = (
            settings.stripe_subscription_annual_price_id if interval == "annual"
            else settings.stripe_subscription_price_id
        )
        if not price_id:
            raise ValidationException("Subscriptions are not configured", code="subscription_not_configured")
        origin = settings.frontend_origin
        return await stripe_client.create_subscription_checkout(
            price_id=price_id,
            success_url=f"{origin}/account?subscribe=success",
            cancel_url=f"{origin}/account?subscribe=cancel",
            metadata={"user_id": str(user_id), "interval": interval},
            idempotency_key=uuid.uuid4().hex,
        )

    async def create_billing_portal(self, user_id: uuid.UUID) -> str:
        """Open the Stripe hosted Billing Portal to manage / cancel. 409 if there is no subscription."""
        sub = await self._repo.get_subscription_by_user(user_id)
        if sub is None or not sub.stripe_customer_id:
            raise ConflictException("No subscription to manage", code="no_subscription")
        origin = get_settings().frontend_origin
        return await stripe_client.create_billing_portal_session(
            customer_id=sub.stripe_customer_id, return_url=f"{origin}/account"
        )

    async def cancel_active_subscription(self, user_id: uuid.UUID) -> bool:
        """Cancel a user's Stripe subscription immediately (operator account takedown). Returns True if a
        subscription was active and cancelled. The Stripe call is best-effort (the webhook
        `customer.subscription.deleted` reconciles too); we set `status='canceled'` locally now so the
        account reflects it without waiting for the webhook. No proration, no refund: we just stop
        charging. Reactivation does NOT recreate it; the user re-subscribes through the normal flow."""
        sub = await self._repo.get_subscription_by_user(user_id)
        if sub is None or sub.status != "active" or not sub.stripe_subscription_id:
            return False
        try:
            await stripe_client.cancel_subscription_now(subscription_id=sub.stripe_subscription_id)
        except Exception:  # noqa: BLE001 — best-effort; the webhook reconciles and we set local state now
            logger.warning("Stripe cancel failed for %s; marking canceled locally", sub.stripe_subscription_id)
        await self._repo.update_subscription_state(
            sub.stripe_subscription_id, status="canceled", cancel_at_period_end=False
        )
        return True

    # ── top-up (overage; subscribe-first) ──
    async def create_topup(
        self, user_id: uuid.UUID, *, pack_id: str | None = None, amount_cents: int | None = None,
    ) -> str:
        """Open a one-time Checkout for overage credits. Requires an active subscription (subscribe-first)."""
        sub = await self._repo.get_subscription_by_user(user_id)
        if sub is None or sub.status != "active":
            raise ConflictException("A subscription is required to buy credits", code="subscription_required")

        if (pack_id is None) == (amount_cents is None):
            raise ValidationException("Provide exactly one of pack_id or amount_cents")

        if pack_id is not None:
            pack = await self._resolve_pack(pack_id)
            if pack is None:
                raise ValidationException("Unknown credit pack")
            charge_cents = int(pack["amount_cents"])
            metadata = {"user_id": str(user_id), "pack_id": str(pack["pack_id"])}
        else:
            charge_cents = int(amount_cents)
            min_cents, max_cents = await self._topup_bounds()
            if charge_cents < min_cents or charge_cents > max_cents:
                raise ValidationException("Top-up amount is out of range")
            credits = charge_cents // await self._rate()
            if credits < 1:
                raise ValidationException("Top-up amount is too small to grant a credit")
            metadata = {"user_id": str(user_id), "credits": str(credits), "amount_cents": str(charge_cents)}

        origin = get_settings().frontend_origin
        return await stripe_client.create_checkout_session(
            amount_cents=charge_cents,
            currency="eur",
            success_url=f"{origin}/account?topup=success",
            cancel_url=f"{origin}/account?topup=cancel",
            metadata=metadata,
            idempotency_key=uuid.uuid4().hex,
        )

    async def _resolve_pack(self, pack_id: str) -> dict | None:
        packs = await self._repo.get_setting("credit_packs") or []
        return next((p for p in packs if p.get("pack_id") == pack_id), None)

    # ── webhook dispatch (the only path that grants top-up credits or resets the allowance) ──
    async def handle_webhook_event(self, event) -> str:
        """Branch a verified Stripe event. Returns a short status string. Unknown events are ignored."""
        event_type = event.get("type")
        obj = (event.get("data") or {}).get("object") or {}

        if event_type in _TOPUP_EVENT_TYPES:
            if obj.get("mode") == "subscription":
                return await self._activate_subscription(event, obj)
            return await self._credit_topup(event, obj)
        if event_type == "invoice.paid":
            return await self._reset_allowance_from_invoice(event, obj)
        if event_type == "invoice.payment_failed":
            return await self._mark_past_due_from_invoice(event, obj)
        if event_type in ("customer.subscription.updated", "customer.subscription.deleted"):
            return await self._sync_subscription_state(event, obj)
        return "ignored"

    async def _notify_user(self, user_id: uuid.UUID, send) -> None:
        """Best-effort lifecycle email to the wallet owner. Loads the recipient and calls `send(user)`.

        Called on a handler's SUCCESS path, after its savepoint releases, so a duplicate/ignored event
        never mails. Never raises into the webhook: a mail hiccup must not fail the 200, and the email is a
        side effect of an already-handled event (the request boundary still owns the final commit)."""
        if user_id is None:
            return
        try:
            user = await self._repo.get_user(user_id)
            if user is None or not user.email:
                return
            await send(user)
        except Exception:  # noqa: BLE001 — mail is best-effort; the webhook must still 200
            logger.warning("Lifecycle email for user %s failed; webhook unaffected.", user_id, exc_info=True)

    # ── top-up crediting ──
    async def _credit_topup(self, event, session) -> str:
        if session.get("payment_status") != "paid":
            return "ignored"  # unpaid/delayed -> wait for async_payment_succeeded
        metadata = session.get("metadata") or {}
        user_id = self._parse_user_id(metadata, event.get("id"))
        if user_id is None:
            return "ignored"

        derived = await self._derive_grant(metadata, session.get("amount_total"), event.get("id"))
        if derived is None:
            return "ignored"
        credits_to_grant, charge_cents = derived

        payment_intent = session.get("payment_intent")
        if isinstance(payment_intent, dict):
            payment_intent = payment_intent.get("id")
        if not payment_intent:
            logger.warning("Stripe webhook %s is paid but has no payment_intent; refusing.", event.get("id"))
            return "ignored"

        try:
            async with self._repo.savepoint():
                await self._repo.add_stripe_event(stripe_event_id=str(event["id"]), type=str(event["type"]))
                wallet = await self._repo.get_or_create_wallet(user_id)
                txn = await self._post(
                    wallet.id,
                    kind="topup",
                    purchased_delta=credits_to_grant,
                    bucket="purchased",
                    amount_cents=charge_cents,
                    stripe_payment_intent_id=str(payment_intent),
                    stripe_event_id=str(event["id"]),
                )
        except IntegrityError:
            logger.info("Stripe webhook %s already processed or not creditable; no change.", event.get("id"))
            return "duplicate"
        await self._notify_user(
            user_id,
            lambda u: credits_emails.send_topup_email(
                to=u.email,
                credits_added=credits_to_grant,
                balance_after=txn.balance_after_credits,
            ),
        )
        return "credited"

    # ── subscription activation (mode=subscription checkout) ──
    async def _activate_subscription(self, event, session) -> str:
        metadata = session.get("metadata") or {}
        user_id = self._parse_user_id(metadata, event.get("id"))
        if user_id is None:
            return "ignored"
        stripe_subscription_id = session.get("subscription")
        if isinstance(stripe_subscription_id, dict):
            stripe_subscription_id = stripe_subscription_id.get("id")
        stripe_customer_id = session.get("customer")
        if isinstance(stripe_customer_id, dict):
            stripe_customer_id = stripe_customer_id.get("id")

        interval = metadata.get("interval") or "monthly"
        if interval not in _VALID_INTERVALS:
            interval = "monthly"
        plan_credits, price_cents = await self._plan_for_interval(interval)
        try:
            async with self._repo.savepoint():
                await self._repo.add_stripe_event(stripe_event_id=str(event["id"]), type=str(event["type"]))
                await self._repo.upsert_subscription(
                    user_id=user_id,
                    stripe_customer_id=str(stripe_customer_id) if stripe_customer_id else None,
                    stripe_subscription_id=str(stripe_subscription_id) if stripe_subscription_id else None,
                    status="active",
                    interval=interval,
                    plan_credits=plan_credits,
                    price_cents=price_cents,
                    current_period_end=None,  # filled by the first invoice.paid / subscription.updated
                    cancel_at_period_end=False,
                )
                wallet = await self._repo.get_or_create_wallet(user_id)
                await self._set_allowance(
                    wallet.id,
                    target=plan_credits,
                    period_end=None,
                    amount_cents=session.get("amount_total"),
                    stripe_event_id=str(event["id"]),
                    kind="subscription_started",
                    interval=interval,
                )
        except IntegrityError:
            logger.info("Subscription activation %s already processed; no change.", event.get("id"))
            return "duplicate"
        await self._notify_user(
            user_id,
            lambda u: credits_emails.send_subscription_started_email(
                to=u.email, interval=interval, plan_credits=plan_credits
            ),
        )
        return "subscribed"

    # ── allowance reset on each paid period ──
    async def _reset_allowance_from_invoice(self, event, invoice) -> str:
        stripe_subscription_id = invoice.get("subscription")
        if isinstance(stripe_subscription_id, dict):
            stripe_subscription_id = stripe_subscription_id.get("id")
        if not stripe_subscription_id:
            return "ignored"  # not a subscription invoice
        period_end = _invoice_period_end(invoice)
        amount_paid = invoice.get("amount_paid")
        # Stripe's first invoice for a new subscription carries billing_reason='subscription_create';
        # the activation (checkout.session.completed) already set the allowance and wrote the
        # `subscription_started` row, so that invoice must NOT write a second (renewal) money row.
        is_create_invoice = invoice.get("billing_reason") == "subscription_create"
        renew_user_id = renew_interval = renew_plan_credits = None
        try:
            async with self._repo.savepoint():
                await self._repo.add_stripe_event(stripe_event_id=str(event["id"]), type=str(event["type"]))
                sub = await self._repo.get_subscription_by_stripe_id(str(stripe_subscription_id))
                if sub is None:
                    # the activation event has not been processed yet; that path will set the allowance
                    return "ignored"
                await self._repo.update_subscription_state(
                    str(stripe_subscription_id),
                    status="active",
                    cancel_at_period_end=sub.cancel_at_period_end,
                    current_period_end=period_end,
                )
                if is_create_invoice:
                    # only advance the renewal date; the started row already recorded this first period
                    wallet = await self._repo.get_or_create_wallet(sub.user_id)
                    await self._repo.set_allowance_period_end(wallet.id, period_end)
                    return "allowance_initialized"
                renew_user_id, renew_interval, renew_plan_credits = sub.user_id, sub.interval, sub.plan_credits
                wallet = await self._repo.get_or_create_wallet(sub.user_id)
                await self._set_allowance(
                    wallet.id,
                    target=sub.plan_credits,
                    period_end=period_end,
                    amount_cents=amount_paid,
                    stripe_event_id=str(event["id"]),
                    kind="subscription_renewed",
                    interval=sub.interval,
                )
        except IntegrityError:
            logger.info("Invoice event %s already processed; allowance not reset twice.", event.get("id"))
            return "duplicate"
        if renew_user_id is not None:
            await self._notify_user(
                renew_user_id,
                lambda u: credits_emails.send_subscription_renewed_email(
                    to=u.email, interval=renew_interval,
                    plan_credits=renew_plan_credits, period_end=period_end,
                ),
            )
        return "allowance_reset"

    # ── subscription status sync (updated / deleted), incl. a portal monthly↔annual switch ──
    async def _sync_subscription_state(self, event, sub_obj) -> str:
        stripe_subscription_id = sub_obj.get("id")
        if not stripe_subscription_id:
            return "ignored"
        status = (
            "canceled" if event.get("type") == "customer.subscription.deleted"
            else _map_stripe_status(sub_obj.get("status"))
        )
        cancel_at_period_end = bool(sub_obj.get("cancel_at_period_end"))
        period_end = _subscription_period_end(sub_obj)

        # A portal-initiated plan switch arrives as customer.subscription.updated carrying the new price.
        # Re-map it to our interval + plan so the next invoice.paid grants the right allowance; an
        # unrecognised price id leaves the plan fields untouched (status still syncs).
        interval = plan_credits = price_cents = None
        new_interval = self._interval_for_price_id(_subscription_price_id(sub_obj))
        if new_interval is not None:
            interval = new_interval
            plan_credits, price_cents = await self._plan_for_interval(new_interval)

        emit_ended = emit_scheduled = False
        notify_user_id = None
        try:
            async with self._repo.savepoint():
                await self._repo.add_stripe_event(stripe_event_id=str(event["id"]), type=str(event["type"]))
                existing = await self._repo.get_subscription_by_stripe_id(str(stripe_subscription_id))
                # Capture the prior state BEFORE the update: a bulk UPDATE can synchronize the in-session
                # row, so reading existing.status afterwards would return the new (canceled) value and defeat
                # the transition guard.
                prior_status = existing.status if existing is not None else None
                prior_user_id = existing.user_id if existing is not None else None
                prior_interval = existing.interval if existing is not None else None
                prior_cancel = existing.cancel_at_period_end if existing is not None else False
                await self._repo.update_subscription_state(
                    str(stripe_subscription_id),
                    status=status,
                    cancel_at_period_end=cancel_at_period_end,
                    current_period_end=period_end,
                    interval=interval,
                    plan_credits=plan_credits,
                    price_cents=price_cents,
                )
                # On the transition into canceled, write one zero-credit informational row so the
                # cancellation shows in the owner's activity. The prior-status guard makes the
                # .updated/.deleted pair (and any re-delivery) write at most one row per cancellation.
                if status == "canceled" and prior_user_id is not None and prior_status != "canceled":
                    wallet = await self._repo.get_or_create_wallet(prior_user_id)
                    await self._post(
                        wallet.id,
                        kind="subscription_canceled",
                        bucket="allowance",
                        interval=prior_interval,
                        stripe_event_id=str(event["id"]),
                    )
                    emit_ended = True
                    notify_user_id = prior_user_id
                # Cancellation scheduled (still active, cancel_at_period_end flips on): confirm with the
                # access-until date. The transition guard keeps it to one email per scheduling.
                elif status != "canceled" and cancel_at_period_end and not prior_cancel and prior_user_id is not None:
                    emit_scheduled = True
                    notify_user_id = prior_user_id
        except IntegrityError:
            logger.info("Subscription state event %s already processed; no change.", event.get("id"))
            return "duplicate"
        if emit_ended:
            await self._notify_user(
                notify_user_id,
                lambda u: credits_emails.send_subscription_ended_email(to=u.email),
            )
        elif emit_scheduled:
            await self._notify_user(
                notify_user_id,
                lambda u: credits_emails.send_subscription_canceled_scheduled_email(
                    to=u.email, period_end=period_end
                ),
            )
        return "subscription_updated"

    # ── failed renewal (dunning): mark past_due; Stripe owns the retry schedule ──
    async def _mark_past_due_from_invoice(self, event, invoice) -> str:
        stripe_subscription_id = invoice.get("subscription")
        if isinstance(stripe_subscription_id, dict):
            stripe_subscription_id = stripe_subscription_id.get("id")
        if not stripe_subscription_id:
            return "ignored"
        invoice_id = invoice.get("id")
        # One informational row per failed invoice: Stripe retries dunning on the SAME invoice across several
        # events (distinct event ids), so key the row on invoice.id rather than the event to avoid spamming.
        failed_key = f"sub_payment_failed:{invoice_id}" if invoice_id else None
        wrote_failed = False
        notify_user_id = None
        try:
            async with self._repo.savepoint():
                await self._repo.add_stripe_event(stripe_event_id=str(event["id"]), type=str(event["type"]))
                sub = await self._repo.get_subscription_by_stripe_id(str(stripe_subscription_id))
                if sub is None:
                    return "ignored"
                # Capture before the bulk update (which may synchronize the in-session row).
                sub_user_id, sub_interval, sub_cancel = sub.user_id, sub.interval, sub.cancel_at_period_end
                await self._repo.update_subscription_state(
                    str(stripe_subscription_id),
                    status="past_due",
                    cancel_at_period_end=sub_cancel,
                )
                if failed_key and await self._repo.get_transaction_by_idempotency_key(failed_key) is None:
                    wallet = await self._repo.get_or_create_wallet(sub_user_id)
                    await self._post(
                        wallet.id,
                        kind="subscription_payment_failed",
                        bucket="allowance",
                        interval=sub_interval,
                        stripe_event_id=str(event["id"]),
                        idempotency_key=failed_key,
                    )
                    wrote_failed = True
                    notify_user_id = sub_user_id
        except IntegrityError:
            logger.info("Payment-failed event %s already processed; no change.", event.get("id"))
            return "duplicate"
        if wrote_failed:
            account_url = f"{get_settings().frontend_origin}/account"
            await self._notify_user(
                notify_user_id,
                lambda u: credits_emails.send_payment_failed_email(
                    to=u.email, account_url=account_url
                ),
            )
        return "past_due"

    @staticmethod
    def _interval_for_price_id(price_id: str | None) -> str | None:
        """Map a Stripe price id to our interval, or None if it is not one of the configured plan prices."""
        if not price_id:
            return None
        settings = get_settings()
        if price_id == settings.stripe_subscription_annual_price_id:
            return "annual"
        if price_id == settings.stripe_subscription_price_id:
            return "monthly"
        return None

    @staticmethod
    def _parse_user_id(metadata: dict, event_id) -> uuid.UUID | None:
        raw = metadata.get("user_id")
        if not raw:
            logger.info("Stripe webhook %s has no Agorem metadata; ignoring.", event_id)
            return None
        try:
            return uuid.UUID(str(raw))
        except (ValueError, TypeError):
            logger.warning("Stripe webhook %s carried an invalid user_id; ignoring.", event_id)
            return None

    async def _derive_grant(self, metadata: dict, amount_total, event_id) -> tuple[int, int] | None:
        """Resolve (credits_to_grant, charge_cents) from the trusted metadata, asserting the paid amount."""
        pack_id = metadata.get("pack_id")
        if pack_id:
            pack = await self._resolve_pack(str(pack_id))
            if pack is None:
                logger.warning("Stripe webhook %s referenced unknown pack %s; ignoring.", event_id, pack_id)
                return None
            if amount_total != int(pack["amount_cents"]):
                logger.warning("Stripe webhook %s amount != pack amount; refusing.", event_id)
                return None
            return int(pack["credits"]), int(pack["amount_cents"])

        credits_raw = metadata.get("credits")
        amount_raw = metadata.get("amount_cents")
        if credits_raw is None or amount_raw is None:
            logger.info("Stripe webhook %s has user metadata but no grant; ignoring.", event_id)
            return None
        try:
            credits_to_grant = int(credits_raw)
            meta_amount = int(amount_raw)
        except (ValueError, TypeError):
            logger.warning("Stripe webhook %s carried a non-integer grant; ignoring.", event_id)
            return None
        if credits_to_grant < 1 or amount_total != meta_amount:
            logger.warning("Stripe webhook %s grant invalid or amount mismatch; refusing.", event_id)
            return None
        return credits_to_grant, meta_amount

    # ── spend (called by products), allowance-first ──
    async def spend(
        self,
        user_id: uuid.UUID,
        *,
        credits: int,
        product_run_id: uuid.UUID | None,
        idempotency_key: str,
        product_slug: str | None = None,
    ) -> CreditTransaction:
        """Debit credits atomically, allowance-first then purchased. Idempotent; PaymentException if short.

        `product_slug` names the product the spend paid for, so the account activity can show it."""
        if credits <= 0:
            raise ValidationException("Spend must be a positive number of credits")
        if not idempotency_key:
            raise ValidationException("An idempotency key is required for a spend")

        existing = await self._repo.get_transaction_by_idempotency_key(idempotency_key)
        if existing is not None:
            return existing

        wallet = await self._repo.get_or_create_wallet(user_id)
        try:
            async with self._repo.savepoint():
                locked = await self._repo.lock_wallet(wallet.id)
                if locked is None:
                    raise NotFoundException("Wallet not found")
                # Capture the pre-update buckets as ints: the guarded UPDATE is an ORM-enabled update
                # that EXPIRES `locked`'s attributes, so reading them afterward would return post-update
                # values (and double-count the deltas).
                allowance_before = locked.allowance_credits
                purchased_before = locked.credits_balance
                # Model C: using credits requires the subscription to grant spend. A frozen wallet (credits
                # held, but no active/past_due plan and not the pre-subscription free taste) is refused so the
                # frontend routes to subscribe; the balance is left untouched (preserved, never destroyed).
                if allowance_before + purchased_before > 0 and not grants_spend(
                    await self._repo.get_subscription_by_user(user_id)
                ):
                    raise _Frozen()
                if allowance_before + purchased_before < credits:
                    raise _FloorBreach()
                from_allowance = min(credits, allowance_before)
                from_purchased = credits - from_allowance
                rowcount = await self._repo.apply_deltas_guarded(
                    wallet.id, allowance_delta=-from_allowance, purchased_delta=-from_purchased
                )
                if rowcount != 1:
                    raise _FloorBreach()
                spendable_after = (allowance_before - from_allowance) + (purchased_before - from_purchased)
                tx = await self._repo.add_transaction(
                    wallet_id=wallet.id,
                    kind="spend",
                    bucket="allowance" if from_allowance > 0 else "purchased",
                    credits_delta=-credits,
                    balance_after_credits=spendable_after,
                    product_run_id=product_run_id,
                    product_slug=product_slug,
                    idempotency_key=idempotency_key,
                )
        except _Frozen:
            raise PaymentException("subscription_inactive", code="subscription_inactive")
        except _FloorBreach:
            raise PaymentException("insufficient_credits", code="insufficient_credits")
        except IntegrityError:
            existing = await self._repo.get_transaction_by_idempotency_key(idempotency_key)
            if existing is not None:
                return existing
            raise
        return tx

    # ── refund (rare, manual / operator-triggered): reverses a top-up against purchased credits ──
    async def refund(
        self,
        transaction_id: uuid.UUID,
        *,
        credits: int | None = None,
        reason: str | None = None,
    ) -> CreditTransaction:
        original = await self._repo.get_transaction(transaction_id)
        if original is None or original.kind != "topup":
            raise NotFoundException("No refundable top-up for that id")

        already_refunded = await self._repo.sum_refunded_credits(original.id)
        remaining = original.credits_delta - already_refunded
        credits_to_reverse = credits if credits is not None else remaining
        if credits_to_reverse <= 0 or credits_to_reverse > remaining:
            raise ValidationException("Refund credits must be within the unrefunded top-up amount")

        original_cents = original.amount_cents or 0
        refund_cents = (
            round(original_cents * credits_to_reverse / original.credits_delta)
            if original.credits_delta else 0
        )
        try:
            async with self._repo.savepoint():
                return await self._post(
                    original.wallet_id,
                    kind="refund",
                    purchased_delta=-credits_to_reverse,
                    bucket="purchased",
                    amount_cents=-refund_cents,
                    reverses_transaction_id=original.id,
                    description=reason,
                )
        except _FloorBreach:
            raise PaymentException("refund_exceeds_balance")

    # ── adjustment (operator/seed only) ──
    async def adjust(
        self,
        user_id: uuid.UUID,
        *,
        credits: int,
        description: str | None = None,
        idempotency_key: str | None = None,
    ) -> CreditTransaction:
        if credits == 0:
            raise ValidationException("Adjustment must be non-zero")
        if idempotency_key:
            existing = await self._repo.get_transaction_by_idempotency_key(idempotency_key)
            if existing is not None:
                return existing

        wallet = await self._repo.get_or_create_wallet(user_id)
        try:
            async with self._repo.savepoint():
                tx = await self._post(
                    wallet.id,
                    kind="adjustment",
                    purchased_delta=credits,
                    bucket="purchased",
                    description=description,
                    idempotency_key=idempotency_key,
                )
        except _FloorBreach:
            raise PaymentException("adjustment_exceeds_balance")
        except IntegrityError:
            if idempotency_key:
                existing = await self._repo.get_transaction_by_idempotency_key(idempotency_key)
                if existing is not None:
                    return existing
            raise
        return tx

    # ── reconciliation ──
    async def reconcile(self, wallet_id: uuid.UUID) -> bool:
        wallet = await self._repo.get_wallet(wallet_id)
        if wallet is None:
            return False
        total = await self._repo.sum_credits_delta(wallet_id)
        return wallet.allowance_credits + wallet.credits_balance == total

    # ── shared locked-posting primitives ──
    async def _post(
        self,
        wallet_id: uuid.UUID,
        *,
        kind: str,
        allowance_delta: int = 0,
        purchased_delta: int = 0,
        bucket: str | None = None,
        **fields,
    ) -> CreditTransaction:
        """Lock the wallet, move both buckets, append one ledger row. Raises _FloorBreach if it would go negative."""
        wallet = await self._repo.lock_wallet(wallet_id)
        if wallet is None:
            raise NotFoundException("Wallet not found")
        new_allowance = wallet.allowance_credits + allowance_delta
        new_purchased = wallet.credits_balance + purchased_delta
        if new_allowance < 0 or new_purchased < 0:
            raise _FloorBreach()
        rowcount = await self._repo.apply_deltas_guarded(
            wallet_id, allowance_delta=allowance_delta, purchased_delta=purchased_delta
        )
        if rowcount != 1:
            raise _FloorBreach()
        if bucket is None:
            bucket = "allowance" if (allowance_delta != 0 and purchased_delta == 0) else "purchased"
        return await self._repo.add_transaction(
            wallet_id=wallet_id,
            kind=kind,
            bucket=bucket,
            credits_delta=allowance_delta + purchased_delta,
            balance_after_credits=new_allowance + new_purchased,
            **fields,
        )

    async def _set_allowance(
        self,
        wallet_id: uuid.UUID,
        *,
        target: int,
        period_end: datetime | None,
        amount_cents: int | None,
        stripe_event_id: str,
        kind: str,
        interval: str | None,
    ) -> None:
        """Set the allowance bucket to `target` (reset, not add) and stamp the reset date, recording the net
        delta as one subscription life-event ledger row (`subscription_started` on activation,
        `subscription_renewed` on a paid renewal) so the spendable total still reconciles to the ledger.
        The row carries the plan `interval` so the activity labels monthly vs annual correctly."""
        locked = await self._repo.lock_wallet(wallet_id)
        if locked is None:
            raise NotFoundException("Wallet not found")
        allowance_before = locked.allowance_credits  # capture before the expiring UPDATE
        purchased_before = locked.credits_balance
        delta = target - allowance_before  # may be 0 or, rarely, negative; floor stays >= 0
        rowcount = await self._repo.apply_deltas_guarded(
            wallet_id, allowance_delta=delta, purchased_delta=0
        )
        if rowcount != 1:
            raise _FloorBreach()
        await self._repo.set_allowance_period_end(wallet_id, period_end)
        await self._repo.add_transaction(
            wallet_id=wallet_id,
            kind=kind,
            bucket="allowance",
            credits_delta=delta,
            balance_after_credits=target + purchased_before,
            amount_cents=amount_cents,
            interval=interval,
            stripe_event_id=stripe_event_id,
        )
