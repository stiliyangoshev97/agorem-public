"""Account endpoints (signed-in only): the user's summary."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.dependencies import get_current_user, get_current_user_any_status
from app.core.rate_limit import RATE_LIMIT_DEFAULT, limiter
from app.db.models.user import User
from app.features.auth.account_controller import AccountController
from app.features.auth.auth_dependencies import get_account_controller
from app.features.auth.auth_schemas import AccountProductsResponse, MeResponse, ProfileUpdateRequest

router = APIRouter(prefix="/api/account", tags=["account"])


@router.get("/me", response_model=MeResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def me(
    request: Request,
    # /me deliberately bypasses the active gate so a deactivated user can still load their account
    # page and read the deactivation banner; every other account action uses get_current_user.
    user: User = Depends(get_current_user_any_status),
    controller: AccountController = Depends(get_account_controller),
) -> MeResponse:
    return await controller.me(user)


@router.patch("/me", response_model=MeResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def update_me(
    request: Request,
    data: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    controller: AccountController = Depends(get_account_controller),
) -> MeResponse:
    """Edit the profile (name, marketing) or complete it (the modal, which also records consent)."""
    return await controller.update_profile(
        user,
        name=data.name,
        marketing_opt_in=data.marketing_opt_in,
        terms_accepted=data.terms_accepted,
    )


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def delete_me(
    request: Request,
    user: User = Depends(get_current_user),
    controller: AccountController = Depends(get_account_controller),
) -> None:
    """Right to erasure: cancel the plan and erase personal data (keeping the lawful financial +
    signed-agreement records anonymised). The SPA discards its stored token to sign out."""
    await controller.delete_account(user)


@router.get("/products", response_model=AccountProductsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def my_products(
    request: Request,
    user: User = Depends(get_current_user),
    controller: AccountController = Depends(get_account_controller),
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> AccountProductsResponse:
    return await controller.my_products(user, limit=limit, offset=offset)
