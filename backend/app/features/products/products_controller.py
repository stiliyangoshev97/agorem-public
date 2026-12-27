"""HTTP mapping for Products: drive the service, shape responses. No business logic here."""

from __future__ import annotations

import logging
import uuid

from app.db.models.product import ProductRun
from app.db.models.user import User
from app.features.products.products_schemas import (
    ProductDetail,
    ProductRunOut,
    ProductsResponse,
    ProductSummary,
    RunRequest,
    RunResponse,
    RunsResponse,
)
from app.features.products.products_service import ProductsService

logger = logging.getLogger(__name__)


class ProductsController:
    def __init__(self, service: ProductsService) -> None:
        self._service = service

    async def list(
        self, *, limit: int, offset: int, email: str | None = None
    ) -> ProductsResponse:
        items, has_more = await self._service.list_products(
            limit=limit, offset=offset, email=email
        )
        return ProductsResponse(
            products=[ProductSummary(**i) for i in items],
            has_more=has_more,
        )

    async def detail(self, *, slug: str, email: str | None = None) -> ProductDetail:
        item = await self._service.get_product_detail(slug=slug, email=email)
        return ProductDetail(**item)

    async def run(self, *, slug: str, user: User, data: RunRequest) -> RunResponse:
        outcome = await self._service.run(slug=slug, user=user, raw_input=data.input)
        return RunResponse(
            run_id=str(outcome.run_id),
            status=outcome.status,
            cost_credits=outcome.cost_credits,
            output=outcome.output,
            error=outcome.error,
        )

    async def runs(self, *, user_id: uuid.UUID, limit: int) -> RunsResponse:
        rows = await self._service.list_runs(user_id=user_id, limit=limit)
        return RunsResponse(runs=[self._run_out(run, slug) for run, slug in rows])

    async def run_detail(self, *, run_id: uuid.UUID, user_id: uuid.UUID) -> ProductRunOut:
        run, slug = await self._service.get_run(run_id=run_id, user_id=user_id)
        return self._run_out(run, slug)

    @staticmethod
    def _run_out(run: ProductRun, slug: str) -> ProductRunOut:
        return ProductRunOut(
            run_id=str(run.id),
            product_slug=slug,
            status=run.status,
            cost_credits=run.cost_credits,
            output=run.output,
            error=run.error,
            created_at=run.created_at,
            completed_at=run.completed_at,
        )
