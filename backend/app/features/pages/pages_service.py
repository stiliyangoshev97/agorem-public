"""Business logic for the public site config: the operator-managed site states.

The announcement + maintenance states live in app_settings (operator-flippable at runtime); `is_operator`
is derived from the caller's optional session cookie so the frontend can exempt the operator from the
maintenance modal without a second round-trip.
"""

from __future__ import annotations

from typing import Any

from app.core.dependencies import is_operator_email
from app.features.pages.pages_repository import PagesRepository
from app.features.pages.pages_schemas import SiteConfigResponse, SiteFlag, SiteMessage, SiteSocial

_ANNOUNCEMENT_KEY = "site_announcement"
_MAINTENANCE_KEY = "site_maintenance"
_SOCIAL_KEY = "site_social"


def _to_flag(raw: Any) -> SiteFlag:
    raw = raw if isinstance(raw, dict) else {}
    message = raw.get("message") if isinstance(raw.get("message"), dict) else {}
    return SiteFlag(
        active=bool(raw.get("active")),
        message=SiteMessage(en=message.get("en")),
    )


def _social_url(raw: Any) -> str | None:
    return raw if isinstance(raw, str) and raw.strip() else None


def _to_social(raw: Any) -> SiteSocial:
    raw = raw if isinstance(raw, dict) else {}
    return SiteSocial(
        facebook=_social_url(raw.get("facebook")),
        x=_social_url(raw.get("x")),
        linkedin=_social_url(raw.get("linkedin")),
    )


class PagesService:
    """Resolves the calm public config the shell needs at first paint."""

    def __init__(self, repository: PagesRepository) -> None:
        self._repo = repository

    async def get_site_config(self, *, email: str | None = None) -> SiteConfigResponse:
        rows = await self._repo.get_settings_map((_ANNOUNCEMENT_KEY, _MAINTENANCE_KEY, _SOCIAL_KEY))
        return SiteConfigResponse(
            is_operator=is_operator_email(email),
            announcement=_to_flag(rows.get(_ANNOUNCEMENT_KEY)),
            maintenance=_to_flag(rows.get(_MAINTENANCE_KEY)),
            social=_to_social(rows.get(_SOCIAL_KEY)),
        )
