"""The product-run engine: charge -> execute -> settle, and the no-auto-refund drain-protection principle.

The credit-spending path on every product run. A fake handler (injected via `register_handler`) runs
deterministically with no LLM call, so these assert the real money machinery: a pre-charge refusal leaves
the user UNCHARGED, a successful run debits exactly the server-computed cost, and a handler failure or a
timeout stays CHARGED (the charge is final on every outcome; the settle and the boot sweep never credit
back, 0.97.0). Real CreditsService, real DB, real commits.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core.exceptions import (
    ConflictException,
    NotFoundException,
    PaymentException,
    ValidationException,
)
from app.features.products import products_service
from tests.credits_helpers import balance, grant, reconciles, set_subscription_status, txs_by_kind, wallet
from tests.products_helpers import (
    failing_runner,
    fetch_run_for_user,
    get_run_row,
    insert_run,
    list_runs_via_service,
    ok_runner,
    respend_for_run,
    run_product,
    runs_for_user,
    seed_product,
    slow_runner,
)


class TestPreChargeRefusals:
    """Everything refused BEFORE the spend commits leaves the wallet untouched and persists no run."""

    async def test_unknown_product_is_404_and_uncharged(self, make_user):
        uid = await make_user()
        await grant(uid, 100)
        with pytest.raises(NotFoundException):
            await run_product(slug="does-not-exist", user_id=uid, raw_input={"text": "hi"})
        assert await balance(uid) == 100
        assert await runs_for_user(uid) == []

    async def test_coming_soon_is_409_and_uncharged(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50, status="coming_soon")
        register_handler(slug, ok_runner)
        with pytest.raises(ConflictException) as exc:
            await run_product(slug=slug, user_id=uid, raw_input={"text": "hi"})
        assert exc.value.code == "product_not_live"
        assert await balance(uid) == 100
        assert await runs_for_user(uid) == []

    async def test_maintenance_is_409_and_uncharged(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50, status="maintenance")
        register_handler(slug, ok_runner)
        with pytest.raises(ConflictException) as exc:
            await run_product(slug=slug, user_id=uid, raw_input={"text": "hi"})
        assert exc.value.code == "product_maintenance"
        assert await balance(uid) == 100
        assert await runs_for_user(uid) == []

    async def test_inactive_product_is_404_and_uncharged(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50, is_active=False)  # is_active gates visibility + runnability
        register_handler(slug, ok_runner)
        with pytest.raises(NotFoundException):
            await run_product(slug=slug, user_id=uid, raw_input={"text": "hi"})
        assert await balance(uid) == 100
        assert await runs_for_user(uid) == []

    async def test_frozen_wallet_is_402_and_rolls_back_the_pending_run(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        await set_subscription_status(uid, "canceled")  # Model C freeze: credits preserved, not spendable
        slug, _ = await seed_product(credits=50)
        register_handler(slug, ok_runner)
        with pytest.raises(PaymentException) as exc:
            await run_product(slug=slug, user_id=uid, raw_input={"text": "hi"})
        assert exc.value.code == "subscription_inactive"
        assert await balance(uid) == 100  # frozen, never destroyed
        assert await runs_for_user(uid) == []  # the pending run rolled back

    async def test_no_handler_is_404_and_uncharged(self, make_user):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50, status="live")  # live, but no handler registered
        with pytest.raises(NotFoundException):
            await run_product(slug=slug, user_id=uid, raw_input={"text": "hi"})
        assert await balance(uid) == 100
        assert await runs_for_user(uid) == []

    async def test_bad_input_is_422_and_uncharged(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50)
        register_handler(slug, ok_runner)  # SampleInput requires `text`
        with pytest.raises(ValidationException):
            await run_product(slug=slug, user_id=uid, raw_input={})  # missing required field
        assert await balance(uid) == 100
        assert await runs_for_user(uid) == []  # validated before create_run; nothing persists

    async def test_insufficient_credits_is_402_and_rolls_back_the_pending_run(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 10)  # has 10
        slug, _ = await seed_product(credits=50)  # costs 50
        register_handler(slug, ok_runner)
        with pytest.raises(PaymentException) as exc:
            await run_product(slug=slug, user_id=uid, raw_input={"text": "hi"})
        assert exc.value.code == "insufficient_credits"
        assert await balance(uid) == 10  # never debited
        assert await runs_for_user(uid) == []  # the pending run was rolled back, never negative


class TestSuccessfulRun:
    async def test_charges_exactly_and_succeeds(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50)
        register_handler(slug, ok_runner)
        outcome = await run_product(slug=slug, user_id=uid, raw_input={"text": "hello"})
        assert outcome.status == "succeeded"
        assert outcome.cost_credits == 50
        assert outcome.output == {"echo": "hello"}
        assert await balance(uid) == 50  # debited exactly the server cost
        run = await get_run_row(outcome.run_id)
        assert run.status == "succeeded" and run.cost_credits == 50
        assert run.output == {"echo": "hello"} and run.error is None
        spends = await txs_by_kind(uid, "spend")
        assert len(spends) == 1 and spends[0].credits_delta == -50
        # the full audit linkage, both directions, keyed on the run id (so a retry cannot double-charge)
        assert run.credit_transaction_id == spends[0].id
        assert spends[0].product_run_id == run.id
        assert spends[0].idempotency_key == run.id.hex
        assert await reconciles(uid)

    async def test_charge_is_idempotent_on_the_run_id(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50)
        register_handler(slug, ok_runner)
        outcome = await run_product(slug=slug, user_id=uid, raw_input={"text": "x"})
        first = (await txs_by_kind(uid, "spend"))[0]
        again = await respend_for_run(uid, credits=50, run_id=outcome.run_id)  # a retry of the same run
        assert again.id == first.id  # the same transaction, not a second charge
        assert await balance(uid) == 50  # not double-charged
        assert len(await txs_by_kind(uid, "spend")) == 1

    async def test_cost_is_server_computed_from_pricing(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=7)  # the product's own price, never client-supplied
        register_handler(slug, ok_runner)
        outcome = await run_product(slug=slug, user_id=uid, raw_input={"text": "x"})
        assert outcome.cost_credits == 7
        assert await balance(uid) == 93

    async def test_free_product_runs_without_charge_or_subscription(self, make_user, register_handler):
        uid = await make_user()  # no credits, no wallet, no subscription
        slug, _ = await seed_product(credits=0)
        register_handler(slug, ok_runner)
        outcome = await run_product(slug=slug, user_id=uid, raw_input={"text": "x"})
        assert outcome.status == "succeeded" and outcome.cost_credits == 0
        assert await txs_by_kind(uid, "spend") == []  # the cost>0 guard skips the charge entirely
        assert await wallet(uid) is None  # a free run never creates a wallet or touches the spend lock


class TestNoAutoRefund:
    """The drain-protection principle (0.97.0): once charged, the charge stands on every outcome."""

    async def test_handler_failure_stays_charged(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50)
        register_handler(slug, failing_runner)
        outcome = await run_product(slug=slug, user_id=uid, raw_input={"text": "x"})
        assert outcome.status == "failed"
        assert await balance(uid) == 50  # charge STANDS, no credit-back
        run = await get_run_row(outcome.run_id)
        assert run.status == "failed" and run.cost_credits == 50
        assert run.credit_transaction_id is not None  # the spend is still linked, not reversed
        assert await txs_by_kind(uid, "refund") == []  # no auto-refund anywhere
        spends = await txs_by_kind(uid, "spend")
        assert len(spends) == 1 and spends[0].credits_delta == -50
        assert await reconciles(uid)

    async def test_timeout_stays_charged(self, make_user, register_handler, monkeypatch):
        monkeypatch.setattr(products_service, "_HANDLER_TIMEOUT", 0.05)
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50)
        register_handler(slug, slow_runner(0.5))  # exceeds the (patched) wall-clock cap
        outcome = await run_product(slug=slug, user_id=uid, raw_input={"text": "x"})
        assert outcome.status == "failed"
        assert await balance(uid) == 50  # the charge stands on our own timeout too
        assert await txs_by_kind(uid, "refund") == []
        assert len(await txs_by_kind(uid, "spend")) == 1  # charged exactly once, never re-charged on timeout
        assert await reconciles(uid)


class TestBootSweep:
    """The boot backstop recovers a run stranded in 'running' (a crash mid-run) without crediting back."""

    async def test_recovers_stranded_run_without_creditback(self, make_user):
        uid = await make_user()
        await grant(uid, 50)  # the wallet reflects a charge that already happened
        _, pid = await seed_product(credits=50)
        old = datetime.now(tz=timezone.utc) - timedelta(minutes=20)
        run_id = await insert_run(
            product_id=pid, user_id=uid, status="running", cost_credits=50, created_at=old
        )
        await products_service.sweep()
        run = await get_run_row(run_id)
        assert run.status == "failed" and run.error == "stranded" and run.completed_at is not None
        assert await balance(uid) == 50  # the stranded charge stays; the sweep never credits back

    async def test_ignores_recent_running_run(self, make_user):
        uid = await make_user()
        _, pid = await seed_product(credits=50)
        run_id = await insert_run(product_id=pid, user_id=uid, status="running", cost_credits=50)  # now
        await products_service.sweep()
        assert (await get_run_row(run_id)).status == "running"  # within the cap, untouched

    async def test_ignores_terminal_runs(self, make_user):
        uid = await make_user()
        _, pid = await seed_product(credits=50)
        old = datetime.now(tz=timezone.utc) - timedelta(minutes=20)
        ok_id = await insert_run(
            product_id=pid, user_id=uid, status="succeeded", cost_credits=50, created_at=old
        )
        await products_service.sweep()
        assert (await get_run_row(ok_id)).status == "succeeded"  # only 'running' is swept

    async def test_recovers_multiple_users_in_isolation(self, make_user):
        u1 = await make_user()
        await grant(u1, 50)
        u2 = await make_user()
        await grant(u2, 50)
        _, p1 = await seed_product(credits=50)
        _, p2 = await seed_product(credits=50)
        old = datetime.now(tz=timezone.utc) - timedelta(minutes=20)
        r1 = await insert_run(product_id=p1, user_id=u1, status="running", cost_credits=50, created_at=old)
        r2 = await insert_run(product_id=p2, user_id=u2, status="running", cost_credits=50, created_at=old)
        await products_service.sweep()
        assert (await get_run_row(r1)).status == "failed" and (await get_run_row(r1)).error == "stranded"
        assert (await get_run_row(r2)).status == "failed" and (await get_run_row(r2)).error == "stranded"
        assert await balance(u1) == 50 and await balance(u2) == 50  # each charge stands, no cross-user leak


class TestBetaGating:
    async def test_non_tester_cannot_run_beta_and_is_uncharged(self, make_user, register_handler):
        uid = await make_user()
        await grant(uid, 100)
        slug, _ = await seed_product(credits=50, status="beta", beta_emails=["someone-else@example.com"])
        register_handler(slug, ok_runner)
        with pytest.raises(ConflictException) as exc:
            await run_product(slug=slug, user_id=uid, raw_input={"text": "hi"})
        assert exc.value.code == "product_not_live"
        assert await balance(uid) == 100
        assert await runs_for_user(uid) == []

    async def test_tester_can_run_beta_case_and_whitespace_insensitive(self, make_user, register_handler):
        uid = await make_user(email="tester@example.com")
        await grant(uid, 100)
        # the allowlist entry differs in case + whitespace; normalization must still match the caller
        slug, _ = await seed_product(credits=50, status="beta", beta_emails=["  Tester@Example.Com "])
        register_handler(slug, ok_runner)
        outcome = await run_product(slug=slug, user_id=uid, raw_input={"text": "x"})
        assert outcome.status == "succeeded"
        assert await balance(uid) == 50


class TestListRuns:
    async def test_returns_newest_first_scoped_to_owner(self, make_user):
        u1 = await make_user()
        u2 = await make_user()
        _, pid = await seed_product(credits=0)
        base = datetime.now(tz=timezone.utc)
        older = await insert_run(
            product_id=pid, user_id=u1, status="succeeded", created_at=base - timedelta(minutes=5)
        )
        newer = await insert_run(product_id=pid, user_id=u1, status="succeeded", created_at=base)
        await insert_run(product_id=pid, user_id=u2, status="succeeded", created_at=base)  # u2's own run
        ids = [run.id for run, _ in await list_runs_via_service(u1)]
        assert ids == [newer, older]  # newest-first, and u2's run never leaks in
        assert len(await list_runs_via_service(u2)) == 1  # u2 sees only its own


class TestOwnership:
    async def test_get_run_is_ownership_scoped(self, make_user, register_handler):
        owner = await make_user()
        await grant(owner, 100)
        other = await make_user()
        slug, _ = await seed_product(credits=10)
        register_handler(slug, ok_runner)
        outcome = await run_product(slug=slug, user_id=owner, raw_input={"text": "x"})
        run, run_slug = await fetch_run_for_user(outcome.run_id, owner)  # the owner reads it
        assert run.id == outcome.run_id and run_slug == slug
        with pytest.raises(NotFoundException):  # a different user gets a 404 (no enumeration)
            await fetch_run_for_user(outcome.run_id, other)
