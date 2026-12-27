"""HTTP mapping for the Operator Dashboard: thin delegation to the service. No business logic here.

The service returns the response models directly; the controller is the HTTP seam (and the place the
route's parsed query/body/identity are handed to the service). The operator guard is applied router-wide.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from app.features.admin import admin_schemas as s
from app.features.admin.admin_service import AdminService


class AdminController:
    def __init__(self, service: AdminService) -> None:
        self._service = service

    # ── leads ──
    async def list_leads(
        self, *, limit: int, offset: int, flagged_only: bool = False
    ) -> s.ClientsListResponse:
        return await self._service.list_leads(limit=limit, offset=offset, flagged_only=flagged_only)

    async def get_lead(self, session_id: uuid.UUID) -> s.LeadDetailResponse:
        return await self._service.get_lead_detail(session_id)

    async def update_lead(self, session_id: uuid.UUID, patch: s.LeadPatch) -> s.LeadUpdateResponse:
        return await self._service.update_lead(session_id, patch)

    async def delete_lead(self, session_id: uuid.UUID) -> None:
        await self._service.delete_lead(session_id)

    # ── free-credit grant ──
    async def grant_credits(self, data: s.GrantCreditsRequest) -> s.GrantCreditsResponse:
        return await self._service.grant_free_credits(data)

    # ── account moderation ──
    async def deactivate_user(
        self, data: s.DeactivateUserRequest, *, operator_id: uuid.UUID
    ) -> s.UserModerationResponse:
        return await self._service.deactivate_user(data, operator_id=operator_id)

    async def reactivate_user(self, data: s.ReactivateUserRequest) -> s.UserModerationResponse:
        return await self._service.reactivate_user(data)

    # ── site settings (announcement + maintenance toggles) ──
    async def get_site_settings(self) -> s.SiteSettingsResponse:
        return await self._service.get_site_settings()

    async def update_site_settings(self, data: s.SiteSettingsUpdateRequest) -> s.SiteSettingsResponse:
        return await self._service.update_site_settings(data)

    # ── feedback inbox (client feedback + problem reports) ──
    async def list_feedback(
        self, *, limit: int, offset: int, kind: str | None, unviewed: bool
    ) -> s.FeedbackListResponse:
        return await self._service.list_feedback(limit=limit, offset=offset, kind=kind, unviewed=unviewed)

    async def mark_feedback_viewed(
        self, feedback_id: uuid.UUID, data: s.FeedbackViewedRequest
    ) -> s.FeedbackViewedResponse:
        return await self._service.mark_feedback_viewed(feedback_id, data.viewed)

    # ── analytics ──
    async def analytics(self, *, date_from: datetime | None, date_to: datetime | None) -> s.AnalyticsResponse:
        return await self._service.analytics(date_from=date_from, date_to=date_to)

    # ── accounts view (point-in-time account-base metrics + a searchable, moderatable list) ──
    async def account_metrics(self) -> s.AccountMetricsResponse:
        return await self._service.account_metrics()

    async def list_accounts(
        self, *, search: str | None, status: str, limit: int, offset: int
    ) -> s.AccountsListResponse:
        return await self._service.list_accounts(
            search=search, status_filter=status, limit=limit, offset=offset
        )

    # ── product match recompute (manual fallback re-scoring; no LLM, no tokens) ──
    async def recompute_matches(self) -> s.RecomputeMatchesResponse:
        return await self._service.recompute_matches()

    # ── product lifecycle (operator-managed status / beta allowlist / client messages) ──
    async def list_products(self) -> s.AdminProductsListResponse:
        return await self._service.list_products()

    async def get_product(self, slug: str) -> s.AdminProductDetail:
        return await self._service.get_product(slug)

    async def update_product(self, slug: str, data: s.AdminProductUpdateRequest) -> s.AdminProductDetail:
        return await self._service.update_product(slug, data)
