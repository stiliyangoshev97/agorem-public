"""Public site config endpoint: GET /api/site/config.

Auth is OPTIONAL: the cookie, if present, is read only to set `is_operator` (so the shell can exempt the
operator from the maintenance modal). The response carries the operator-managed announcement +
maintenance states.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.core.dependencies import AuthIdentity, get_optional_identity
from app.core.rate_limit import RATE_LIMIT_DEFAULT, limiter
from app.features.pages.pages_controller import PagesController
from app.features.pages.pages_dependencies import get_controller
from app.features.pages.pages_schemas import SiteConfigResponse

router = APIRouter(prefix="/api/site", tags=["pages"])


@router.get("/config", response_model=SiteConfigResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_site_config(
    request: Request,
    identity: AuthIdentity | None = Depends(get_optional_identity),
    controller: PagesController = Depends(get_controller),
) -> SiteConfigResponse:
    """The calm public config the shell renders against (announcement + maintenance)."""
    return await controller.get_site_config(email=identity.email if identity else None)
