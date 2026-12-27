"""DI chain for the Operator Dashboard: session -> repositories -> service -> controller.

All repositories share the one request session; admin owns no money logic (the free-credit grant
delegates to the credits service, and match recompute to the matching service).
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.admin.admin_controller import AdminController
from app.features.admin.admin_repository import AdminRepository
from app.features.admin.admin_service import AdminService
from app.features.credits.credits_repository import CreditsRepository
from app.features.credits.credits_service import CreditsService
from app.features.feedback.feedback_repository import FeedbackRepository
from app.features.matching.matching_repository import MatchingRepository
from app.features.matching.matching_service import MatchingService


def get_admin_controller(session: AsyncSession = Depends(get_async_session)) -> AdminController:
    service = AdminService(
        AdminRepository(session),
        matching=MatchingService(MatchingRepository(session)),  # manual match recompute fallback
        credits=CreditsService(CreditsRepository(session)),  # the operator free-credit grant (positive adjust)
        feedback=FeedbackRepository(session),  # the client feedback + problem-report inbox
    )
    return AdminController(service)
