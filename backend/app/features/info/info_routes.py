"""Info endpoints: open, no-email clickable Q&A. (The scoped RAG chatbot was removed; Anthropic-only.)"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.core.rate_limit import RATE_LIMIT_DEFAULT, limiter
from app.features.info.info_controller import InfoController
from app.features.info.info_dependencies import get_info_controller
from app.features.info.info_schemas import InfoQuestionsResponse

router = APIRouter(prefix="/api/info", tags=["info"])


@router.get("/questions", response_model=InfoQuestionsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_questions(
    request: Request,
    controller: InfoController = Depends(get_info_controller),
) -> InfoQuestionsResponse:
    return await controller.questions()
