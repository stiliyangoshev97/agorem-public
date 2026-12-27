"""Credits & Wallet endpoints. Reads are own-wallet only (BOLA-safe); the webhook is the only
unauthenticated route, protected by Stripe signature + idempotency instead of a JWT.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from slowapi.util import get_remote_address

from app.core.dependencies import get_current_user
from app.core.maintenance import require_app_available
from app.core.rate_limit import (
    RATE_LIMIT_CREDITS_TOPUP,
    RATE_LIMIT_CREDITS_TOPUP_DAILY,
    RATE_LIMIT_DEFAULT,
    limiter,
)
from app.db.models.user import User
from app.features.credits.credits_controller import CreditsController
from app.features.credits.credits_dependencies import get_credits_controller
from app.features.credits.credits_schemas import (
    PacksResponse,
    PortalResponse,
    SubscribeRequest,
    SubscribeResponse,
    TopupRequest,
    TopupResponse,
    TransactionsResponse,
    WalletResponse,
    WebhookResponse,
)

router = APIRouter(prefix="/api/credits", tags=["credits"])


@router.get("/wallet", response_model=WalletResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_wallet(
    request: Request,
    user: User = Depends(get_current_user),
    controller: CreditsController = Depends(get_credits_controller),
) -> WalletResponse:
    return await controller.wallet(user.id)


@router.get("/packs", response_model=PacksResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_packs(
    request: Request,
    controller: CreditsController = Depends(get_credits_controller),
) -> PacksResponse:
    return await controller.packs()


@router.post("/subscribe", response_model=SubscribeResponse)
@limiter.limit(RATE_LIMIT_CREDITS_TOPUP)
async def subscribe(
    request: Request,
    body: SubscribeRequest | None = None,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: CreditsController = Depends(get_credits_controller),
) -> SubscribeResponse:
    return await controller.subscribe(user.id, interval=body.interval if body else "monthly")


@router.post("/portal", response_model=PortalResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def billing_portal(
    request: Request,
    user: User = Depends(get_current_user),
    controller: CreditsController = Depends(get_credits_controller),
) -> PortalResponse:
    return await controller.portal(user.id)


@router.post("/topup", response_model=TopupResponse)
@limiter.limit(RATE_LIMIT_CREDITS_TOPUP_DAILY)  # per-user (default key)
@limiter.limit(RATE_LIMIT_CREDITS_TOPUP, key_func=get_remote_address)  # per-IP burst
async def create_topup(
    request: Request,
    data: TopupRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: CreditsController = Depends(get_credits_controller),
) -> TopupResponse:
    return await controller.topup(user.id, pack_id=data.pack_id, amount_cents=data.amount_cents)


@router.get("/transactions", response_model=TransactionsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_transactions(
    request: Request,
    limit: int = Query(default=5, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    controller: CreditsController = Depends(get_credits_controller),
) -> TransactionsResponse:
    return await controller.transactions(user.id, limit=limit, offset=offset)


@router.post("/webhook", response_model=WebhookResponse)
async def stripe_webhook(
    request: Request,
    controller: CreditsController = Depends(get_credits_controller),
) -> WebhookResponse:
    """Stripe webhook: signature-verified over the RAW body, idempotent. No JWT, no rate limit.

    Reading request.body() here is the contract that no middleware may consume or rewrite the raw body.
    """
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    return await controller.handle_webhook(payload, sig_header)
