"""HTTP mapping for Matching: drive the service, shape responses. No business logic here."""

from __future__ import annotations

import uuid

from app.features.matching.matching_schemas import AccountMatchesResponse, MatchedProduct
from app.features.matching.matching_service import MatchingService


class MatchingController:
    def __init__(self, service: MatchingService) -> None:
        self._service = service

    async def account_matches(self, *, user_id: uuid.UUID) -> AccountMatchesResponse:
        items = await self._service.account_matches(user_id=user_id)
        # A non-empty list already implies a completed diagnostic, so only pay the extra query when empty.
        has_diagnostic = bool(items) or await self._service.has_diagnostic(user_id)
        return AccountMatchesResponse(
            products=[MatchedProduct(**i) for i in items], has_diagnostic=has_diagnostic
        )
