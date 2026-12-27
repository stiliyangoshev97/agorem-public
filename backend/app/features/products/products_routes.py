"""Products endpoints. Browse is public; running is authenticated + credit-charged. Run reads are own-only.

Route ordering matters: the static `/runs` paths are declared BEFORE `/{slug}` so a request to
`/api/products/runs` is not captured as a product slug.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request

from app.core.dependencies import AuthIdentity, get_current_user, get_optional_identity
from app.core.maintenance import require_app_available
from app.core.rate_limit import RATE_LIMIT_DEFAULT, RATE_LIMIT_LLM, limiter
from app.db.models.user import User
from app.features.products.products_controller import ProductsController
from app.features.products.products_dependencies import get_products_controller
from app.features.products.products_schemas import (
    ProductDetail,
    ProductRunOut,
    ProductsResponse,
    RunRequest,
    RunResponse,
    RunsResponse,
)

router = APIRouter(prefix="/api/products", tags=["products"])


@router.get("", response_model=ProductsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_products(
    request: Request,
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    identity: AuthIdentity | None = Depends(get_optional_identity),
    controller: ProductsController = Depends(get_products_controller),
) -> ProductsResponse:
    return await controller.list(
        limit=limit, offset=offset, email=identity.email if identity else None
    )


@router.get("/runs", response_model=RunsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_runs(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    controller: ProductsController = Depends(get_products_controller),
) -> RunsResponse:
    return await controller.runs(user_id=user.id, limit=limit)


@router.get("/runs/{run_id}", response_model=ProductRunOut)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_run(
    request: Request,
    run_id: uuid.UUID,
    user: User = Depends(get_current_user),
    controller: ProductsController = Depends(get_products_controller),
) -> ProductRunOut:
    return await controller.run_detail(run_id=run_id, user_id=user.id)


@router.post("/{slug}/run", response_model=RunResponse)
@limiter.limit(RATE_LIMIT_LLM)
async def run_product(
    request: Request,
    slug: str,
    data: RunRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: ProductsController = Depends(get_products_controller),
) -> RunResponse:
    # This generic run path invokes no LLM today (the products handler registry is empty; the two live
    # products have their own routes). Before wiring the first handler that calls Claude, add the
    # Turnstile-before-LLM gate here (verify_turnstile, as ai_agreements/scan does) per the CLAUDE.md
    # mandate: the route is authenticated and rate-limited but has no bot check yet.
    return await controller.run(slug=slug, user=user, data=data)


@router.get("/{slug}", response_model=ProductDetail)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_product(
    request: Request,
    slug: str,
    identity: AuthIdentity | None = Depends(get_optional_identity),
    controller: ProductsController = Depends(get_products_controller),
) -> ProductDetail:
    return await controller.detail(slug=slug, email=identity.email if identity else None)
