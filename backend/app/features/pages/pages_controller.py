"""HTTP mapping for the site config endpoint: service result → Pydantic response."""

from __future__ import annotations

from app.features.pages.pages_schemas import SiteConfigResponse
from app.features.pages.pages_service import PagesService


class PagesController:
    def __init__(self, service: PagesService) -> None:
        self._service = service

    async def get_site_config(self, *, email: str | None = None) -> SiteConfigResponse:
        return await self._service.get_site_config(email=email)
