"""DI chain for the client feedback channel: session -> repository -> service -> controller."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.features.feedback.feedback_controller import FeedbackController
from app.features.feedback.feedback_repository import FeedbackRepository
from app.features.feedback.feedback_service import FeedbackService


def get_feedback_controller(session: AsyncSession = Depends(get_async_session)) -> FeedbackController:
    return FeedbackController(FeedbackService(FeedbackRepository(session)))
