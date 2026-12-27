"""Client feedback endpoint. Signed-in only, per-user rate-limited (10/hour + 20/day), no AI, no spend.

Deliberately NOT maintenance-guarded: a problem report is exactly what a client needs to send when a
product is broken during maintenance, and both kinds are cheap non-spend writes.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status

from app.core.dependencies import AuthIdentity, get_current_identity
from app.core.rate_limit import RATE_LIMIT_FEEDBACK, RATE_LIMIT_FEEDBACK_DAILY, limiter
from app.features.feedback.feedback_controller import FeedbackController
from app.features.feedback.feedback_dependencies import get_feedback_controller
from app.features.feedback.feedback_schemas import FeedbackCreateRequest, FeedbackCreateResponse

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackCreateResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_FEEDBACK)
@limiter.limit(RATE_LIMIT_FEEDBACK_DAILY)
async def submit_feedback(
    request: Request,
    data: FeedbackCreateRequest,
    identity: AuthIdentity = Depends(get_current_identity),
    controller: FeedbackController = Depends(get_feedback_controller),
) -> FeedbackCreateResponse:
    return await controller.submit(user_id=identity.id, data=data)
