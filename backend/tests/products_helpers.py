"""Helpers for the product-run engine tests: seed a product, drive a run through the real service, and read
back run/wallet state. The handler is a FAKE injected into the HANDLERS registry (the `register_handler`
fixture), so a run executes deterministically with no LLM call. The charge/settle path is the real one
(real CreditsService, real DB, real commits), so these are genuine integration tests of the money-spending
path."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.db.models.product import Product, ProductRun
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from app.features.products.products_repository import ProductsRepository
from app.features.products.products_service import ProductsService, RunOutcome


class SampleInput(BaseModel):
    """A minimal handler input model: `text` is required, so omitting it (or sending an extra field) fails
    validation BEFORE any charge (the pre-charge 422 path)."""

    model_config = ConfigDict(extra="forbid")
    text: str


async def seed_product(
    *,
    credits: int,
    status: str = "live",
    beta_emails: list[str] | None = None,
    is_active: bool = True,
) -> tuple[str, uuid.UUID]:
    """Insert a product with a unique `test-*` slug (the harness sweeps these between tests, since `products`
    is a preserved seed table). Returns (slug, product_id)."""
    slug = f"test-{uuid.uuid4().hex[:12]}"
    async with async_session_factory() as session:
        product = Product(
            id=uuid.uuid4(),
            slug=slug,
            content={"en": {"title": "Test Product", "what": "does one thing", "who": "for testers"}},
            pricing={"type": "flat", "credits": credits},
            input_schema={},
            status=status,
            beta_emails=beta_emails or [],
            is_active=is_active,
        )
        session.add(product)
        await session.commit()
        return slug, product.id


def _service(session) -> ProductsService:
    return ProductsService(ProductsRepository(session), credits=CreditsService(CreditsRepository(session)))


async def run_product(*, slug: str, user_id: uuid.UUID, raw_input: dict[str, Any]) -> RunOutcome:
    """Drive one run through the real service (charge -> execute fake handler -> settle on a fresh session)."""
    async with async_session_factory() as session:
        user = await session.get(User, user_id)
        return await _service(session).run(slug=slug, user=user, raw_input=raw_input)


async def fetch_run_for_user(run_id: uuid.UUID, user_id: uuid.UUID) -> tuple[ProductRun, str]:
    """Through the service's ownership-scoped read (raises NotFoundException for a non-owner)."""
    async with async_session_factory() as session:
        return await _service(session).get_run(run_id=run_id, user_id=user_id)


async def list_runs_via_service(user_id: uuid.UUID, *, limit: int = 10) -> list[tuple[ProductRun, str]]:
    async with async_session_factory() as session:
        return await _service(session).list_runs(user_id=user_id, limit=limit)


async def respend_for_run(user_id: uuid.UUID, *, credits: int, run_id: uuid.UUID):
    """Re-issue the same run's charge (idempotency_key = run.id.hex), to prove a retry never double-charges."""
    async with async_session_factory() as session:
        tx = await CreditsService(CreditsRepository(session)).spend(
            user_id, credits=credits, product_run_id=run_id, idempotency_key=run_id.hex, product_slug=None
        )
        await session.commit()
        return tx


async def get_run_row(run_id: uuid.UUID) -> ProductRun | None:
    async with async_session_factory() as session:
        return await session.scalar(select(ProductRun).where(ProductRun.id == run_id))


async def runs_for_user(user_id: uuid.UUID) -> list[ProductRun]:
    async with async_session_factory() as session:
        return list(await session.scalars(select(ProductRun).where(ProductRun.user_id == user_id)))


async def insert_run(
    *,
    product_id: uuid.UUID,
    user_id: uuid.UUID,
    status: str,
    cost_credits: int = 0,
    created_at: datetime | None = None,
    error: str | None = None,
) -> uuid.UUID:
    """Insert a run row directly (the sweep tests need a 'running' row with an old created_at)."""
    kwargs: dict[str, Any] = dict(
        id=uuid.uuid4(),
        product_id=product_id,
        user_id=user_id,
        input={"text": "x"},
        status=status,
        cost_credits=cost_credits,
        error=error,
    )
    if created_at is not None:
        kwargs["created_at"] = created_at
    async with async_session_factory() as session:
        run = ProductRun(**kwargs)
        session.add(run)
        await session.commit()
        return run.id


# Fake handler runners (no LLM): a success returns output, a failure raises, a slow one tests the cap.
async def ok_runner(validated: dict[str, Any]) -> dict[str, Any]:
    return {"echo": validated.get("text")}


async def failing_runner(validated: dict[str, Any]) -> dict[str, Any]:
    raise RuntimeError("handler blew up")


def slow_runner(seconds: float):
    import asyncio

    async def _run(validated: dict[str, Any]) -> dict[str, Any]:
        await asyncio.sleep(seconds)
        return {"echo": "too late"}

    return _run
