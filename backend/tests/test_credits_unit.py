"""Pure-unit tests for the credits helpers (no DB): the Model C predicate + the Stripe field mappers."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from app.config import get_settings
from app.features.credits.credits_service import (
    CreditsService,
    _epoch_to_dt,
    _map_stripe_status,
    grants_spend,
)


def _sub(status: str) -> SimpleNamespace:
    return SimpleNamespace(status=status)


async def test_grants_spend_model_c():
    assert grants_spend(None) is True  # never subscribed -> the free taste is usable
    assert grants_spend(_sub("active")) is True
    assert grants_spend(_sub("past_due")) is True  # dunning: deliberately not cut off
    assert grants_spend(_sub("canceled")) is False  # frozen, preserved
    assert grants_spend(_sub("incomplete")) is False


async def test_map_stripe_status():
    assert _map_stripe_status("active") == "active"
    assert _map_stripe_status("trialing") == "active"
    assert _map_stripe_status("past_due") == "past_due"
    assert _map_stripe_status("unpaid") == "past_due"
    assert _map_stripe_status("canceled") == "canceled"
    assert _map_stripe_status("incomplete_expired") == "canceled"
    assert _map_stripe_status("incomplete") == "incomplete"
    assert _map_stripe_status("a_new_stripe_status") == "incomplete"
    assert _map_stripe_status(None) == "incomplete"


async def test_epoch_to_dt():
    assert _epoch_to_dt(None) is None
    assert _epoch_to_dt(0) is None  # falsy -> None by the guard
    parsed = _epoch_to_dt(1_700_000_000)
    assert isinstance(parsed, datetime) and parsed.tzinfo == timezone.utc
    assert _epoch_to_dt("not-an-int") is None


async def test_interval_for_price_id():
    settings = get_settings()
    settings.stripe_subscription_price_id = "price_monthly_test"
    settings.stripe_subscription_annual_price_id = "price_annual_test"
    assert CreditsService._interval_for_price_id("price_monthly_test") == "monthly"
    assert CreditsService._interval_for_price_id("price_annual_test") == "annual"
    assert CreditsService._interval_for_price_id("price_unrecognised") is None
    assert CreditsService._interval_for_price_id(None) is None
