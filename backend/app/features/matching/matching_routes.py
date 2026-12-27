"""Matching endpoints. The account "products that now fit you" view (signed-in, ownership-scoped)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.core.dependencies import get_current_user
from app.core.rate_limit import RATE_LIMIT_DEFAULT, limiter
from app.db.models.user import User
from app.features.matching.matching_controller import MatchingController
from app.features.matching.matching_dependencies import get_matching_controller
from app.features.matching.matching_schemas import AccountMatchesResponse

router = APIRouter(prefix="/api/account/matches", tags=["matching"])


@router.get("", response_model=AccountMatchesResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def account_matches(
    request: Request,
    user: User = Depends(get_current_user),
    controller: MatchingController = Depends(get_matching_controller),
) -> AccountMatchesResponse:
    return await controller.account_matches(user_id=user.id)
