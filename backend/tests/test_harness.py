"""Validates the harness itself: the test DB is up, migrations ran, seeds are present, isolation works."""

from __future__ import annotations

from sqlalchemy import func, select

from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService


async def test_db_migrated_and_seeded(make_user):
    user_id = await make_user()
    async with async_session_factory() as session:
        service = CreditsService(CreditsRepository(session))
        wallet = await service._repo.get_or_create_wallet(user_id)
        await session.commit()
        assert await service.reconcile(wallet.id) is True
        packs = await service.list_packs()
        assert packs["subscription_price_cents"] == 999  # seeded app_settings reachable
        assert packs["subscription_allowance_credits"] > 0


async def test_isolation_truncates_between_tests():
    # The autouse truncate runs before each test, so no user from a prior test leaks in.
    async with async_session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(User))
    assert count == 0
