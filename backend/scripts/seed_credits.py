"""Grant test credits to a user via an append-only `adjustment` entry. Fixture, not an assertion.

Uses the same locked, guarded, reconcilable path as real crediting (amount_cents null), so other
feature scripts (e.g. products) have spendable credits without touching Stripe.

Run from backend/ AFTER `alembic upgrade head`:
    .venv/bin/python -m scripts.seed_credits someone@example.com 1000
"""

from __future__ import annotations

import asyncio
import sys
import uuid

from sqlalchemy import select

from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService


async def _seed(email: str, credits: int) -> None:
    async with async_session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(id=uuid.uuid4(), name=email.split("@")[0], email=email)
            session.add(user)
            await session.flush()

        service = CreditsService(CreditsRepository(session))
        await service.adjust(user.id, credits=credits, description="seed_credits fixture")
        await session.commit()

        balance = await service.get_balance(user.id)
        print(f"Granted {credits} credits to {email}. Balance now {balance}.")


def main() -> None:
    if len(sys.argv) != 3:
        print("usage: python -m scripts.seed_credits <email> <credits>")
        sys.exit(1)
    email = sys.argv[1].strip().lower()
    try:
        credits = int(sys.argv[2])
    except ValueError:
        print("credits must be an integer")
        sys.exit(1)
    asyncio.run(_seed(email, credits))


if __name__ == "__main__":
    main()
