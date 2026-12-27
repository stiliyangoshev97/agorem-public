"""Account "Signed documents" surface: a signed-in user lists his own agreements (signed + pending).

Every read is ownership-scoped by the cookie user_id; the agreements feature owns this read (it reuses
the agreements service/repository) so the layering stays clean. The download links resolve to the
owner-only PDF route in agreements_routes.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.core.dependencies import get_current_user
from app.core.rate_limit import RATE_LIMIT_DEFAULT, limiter
from app.db.models.user import User
from app.features.agreements.agreements_controller import AgreementsController
from app.features.agreements.agreements_dependencies import get_agreements_controller
from app.features.agreements.agreements_schemas import AgreementsListResponse

router = APIRouter(prefix="/api/account/agreements", tags=["account-agreements"])


@router.get("", response_model=AgreementsListResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_agreements(
    request: Request,
    user: User = Depends(get_current_user),
    controller: AgreementsController = Depends(get_agreements_controller),
) -> AgreementsListResponse:
    return await controller.account_list(user_id=user.id)
