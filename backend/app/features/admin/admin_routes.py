"""Operator Dashboard endpoints. The operator guard is applied to the WHOLE router, so no admin route
can exist without it; a non-operator gets a constant-shape 403 that hints nothing about an admin surface.

Reuses existing data (diagnostic sessions, credits, settings) + the leads overlay (a contacted flag + one note), plus a manual
match-recompute fallback and a bounded free-credit grant.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.core.dependencies import get_current_operator
from app.core.rate_limit import RATE_LIMIT_DEFAULT, limiter
from app.db.models.user import User
from app.features.admin.admin_controller import AdminController
from app.features.admin.admin_dependencies import get_admin_controller
from app.features.admin.admin_schemas import (
    AccountMetricsResponse,
    AccountsListResponse,
    AdminProductDetail,
    AdminProductsListResponse,
    AdminProductUpdateRequest,
    AnalyticsResponse,
    ClientsListResponse,
    DeactivateUserRequest,
    FeedbackListResponse,
    FeedbackViewedRequest,
    FeedbackViewedResponse,
    GrantCreditsRequest,
    GrantCreditsResponse,
    LeadDetailResponse,
    LeadPatch,
    LeadUpdateResponse,
    ReactivateUserRequest,
    RecomputeMatchesResponse,
    SiteSettingsResponse,
    SiteSettingsUpdateRequest,
    UserModerationResponse,
    WhoamiResponse,
)

# Every route inherits the operator guard (and the per-user rate limits below).
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(get_current_operator)])


@router.get("/whoami", response_model=WhoamiResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def whoami(request: Request, operator: User = Depends(get_current_operator)) -> WhoamiResponse:
    return WhoamiResponse(email=operator.email, is_operator=True)


# ── leads pipeline (a client list, grouped by email) ──
@router.get("/leads", response_model=ClientsListResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_leads(
    request: Request,
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    flagged: bool = Query(default=False),
    controller: AdminController = Depends(get_admin_controller),
) -> ClientsListResponse:
    return await controller.list_leads(limit=limit, offset=offset, flagged_only=flagged)


@router.get("/leads/{session_id}", response_model=LeadDetailResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_lead(
    request: Request,
    session_id: uuid.UUID,
    controller: AdminController = Depends(get_admin_controller),
) -> LeadDetailResponse:
    return await controller.get_lead(session_id)


@router.patch("/leads/{session_id}", response_model=LeadUpdateResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def update_lead(
    request: Request,
    session_id: uuid.UUID,
    data: LeadPatch,
    controller: AdminController = Depends(get_admin_controller),
) -> LeadUpdateResponse:
    return await controller.update_lead(session_id, data)


@router.delete("/leads/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def delete_lead(
    request: Request,
    session_id: uuid.UUID,
    response: Response,
    controller: AdminController = Depends(get_admin_controller),
) -> Response:
    await controller.delete_lead(session_id)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


# ── free-credit grant (a bounded positive adjustment so a user can try a product) ──
@router.post("/credits/grant", response_model=GrantCreditsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def grant_credits(
    request: Request,
    data: GrantCreditsRequest,
    controller: AdminController = Depends(get_admin_controller),
) -> GrantCreditsResponse:
    return await controller.grant_credits(data)


# ── account moderation (deactivate / reactivate an abused account) ──
@router.post("/users/deactivate", response_model=UserModerationResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def deactivate_user(
    request: Request,
    data: DeactivateUserRequest,
    operator: User = Depends(get_current_operator),
    controller: AdminController = Depends(get_admin_controller),
) -> UserModerationResponse:
    return await controller.deactivate_user(data, operator_id=operator.id)


@router.post("/users/reactivate", response_model=UserModerationResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def reactivate_user(
    request: Request,
    data: ReactivateUserRequest,
    controller: AdminController = Depends(get_admin_controller),
) -> UserModerationResponse:
    return await controller.reactivate_user(data)


# ── site settings (operator-managed announcement + maintenance toggles) ──
@router.get("/site", response_model=SiteSettingsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_site_settings(
    request: Request,
    controller: AdminController = Depends(get_admin_controller),
) -> SiteSettingsResponse:
    return await controller.get_site_settings()


@router.patch("/site", response_model=SiteSettingsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def update_site_settings(
    request: Request,
    data: SiteSettingsUpdateRequest,
    controller: AdminController = Depends(get_admin_controller),
) -> SiteSettingsResponse:
    return await controller.update_site_settings(data)


# ── feedback inbox (client feedback + problem reports; read + acknowledge) ──
@router.get("/feedback", response_model=FeedbackListResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_feedback(
    request: Request,
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    kind: str | None = Query(default=None, pattern="^(feedback|problem)$"),
    unviewed: bool = Query(default=False),
    controller: AdminController = Depends(get_admin_controller),
) -> FeedbackListResponse:
    return await controller.list_feedback(limit=limit, offset=offset, kind=kind, unviewed=unviewed)


@router.patch("/feedback/{feedback_id}", response_model=FeedbackViewedResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def mark_feedback_viewed(
    request: Request,
    feedback_id: uuid.UUID,
    data: FeedbackViewedRequest,
    controller: AdminController = Depends(get_admin_controller),
) -> FeedbackViewedResponse:
    return await controller.mark_feedback_viewed(feedback_id, data)


# ── analytics ──
@router.get("/analytics", response_model=AnalyticsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def analytics(
    request: Request,
    date_from: datetime | None = Query(default=None, alias="from"),
    date_to: datetime | None = Query(default=None, alias="to"),
    controller: AdminController = Depends(get_admin_controller),
) -> AnalyticsResponse:
    return await controller.analytics(date_from=date_from, date_to=date_to)


# ── accounts view (point-in-time account-base metrics + a searchable, moderatable list) ──
# Static /accounts/metrics is declared before /accounts so it is never captured as a query of the list.
@router.get("/accounts/metrics", response_model=AccountMetricsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def account_metrics(
    request: Request,
    controller: AdminController = Depends(get_admin_controller),
) -> AccountMetricsResponse:
    return await controller.account_metrics()


@router.get("/accounts", response_model=AccountsListResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_accounts(
    request: Request,
    search: str | None = Query(default=None, max_length=254),
    status: str = Query(default="all", pattern="^(all|active|blocked)$"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    controller: AdminController = Depends(get_admin_controller),
) -> AccountsListResponse:
    return await controller.list_accounts(search=search, status=status, limit=limit, offset=offset)


# ── product match recompute (manual fallback re-scoring; no LLM, no tokens) ──
@router.post("/products/recompute-matches", response_model=RecomputeMatchesResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def recompute_matches(
    request: Request,
    controller: AdminController = Depends(get_admin_controller),
) -> RecomputeMatchesResponse:
    return await controller.recompute_matches()


# ── product lifecycle (operator-managed status / beta allowlist / client messages; content stays in seeds) ──
# Declared after the static /products/recompute-matches above so that path is never captured as a {slug}.
@router.get("/products", response_model=AdminProductsListResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_products(
    request: Request,
    controller: AdminController = Depends(get_admin_controller),
) -> AdminProductsListResponse:
    return await controller.list_products()


@router.get("/products/{slug}", response_model=AdminProductDetail)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_product(
    request: Request,
    slug: str,
    controller: AdminController = Depends(get_admin_controller),
) -> AdminProductDetail:
    return await controller.get_product(slug)


@router.patch("/products/{slug}", response_model=AdminProductDetail)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def update_product(
    request: Request,
    slug: str,
    data: AdminProductUpdateRequest,
    controller: AdminController = Depends(get_admin_controller),
) -> AdminProductDetail:
    return await controller.update_product(slug, data)
