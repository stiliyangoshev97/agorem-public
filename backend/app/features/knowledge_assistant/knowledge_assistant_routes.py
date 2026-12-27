"""Knowledge Assistant endpoints: owner configuration (signed in) + the public ask surface (no account).

Owner routes are ownership-scoped (cross-user -> 404). Public routes are token-addressed, timing-floored,
and Turnstile-gated before any embed/LLM call; the owner's credits pay for each answer. Route ordering:
the static owner paths are declared before the public `/ask/{token}` variants.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import StreamingResponse

from app.core.dependencies import get_current_user
from app.core.maintenance import require_app_available
from app.core.rate_limit import (
    RATE_LIMIT_DEFAULT,
    RATE_LIMIT_KNOWLEDGE_ASK,
    RATE_LIMIT_KNOWLEDGE_EMBED,
    RATE_LIMIT_KNOWLEDGE_UNLOCK,
    limiter,
)
from app.core.turnstile import verify_turnstile
from app.db.models.user import User
from app.features.knowledge_assistant.knowledge_assistant_controller import KnowledgeAssistantController
from app.features.knowledge_assistant.knowledge_assistant_dependencies import (
    get_knowledge_assistant_controller,
)
from app.features.knowledge_assistant.knowledge_assistant_schemas import (
    AddSourceResponse,
    AskRequest,
    AssistantResponse,
    PasswordRequest,
    PasswordResponse,
    RegenerateLinkResponse,
    RoomMetaResponse,
    SourcesListResponse,
    SuggestedQuestionsResponse,
    UnlockRequest,
    UnlockResponse,
    UpdateSuggestedQuestionsRequest,
)

router = APIRouter(prefix="/api/knowledge-assistant", tags=["knowledge-assistant"])

_ACTION_EMBED = "knowledge_embed"
_ACTION_ASK = "knowledge_ask"
_ACTION_UNLOCK = "knowledge_unlock"


def _remote_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ── owner: the one assistant + its sources ──
@router.get("", response_model=AssistantResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_assistant(
    request: Request,
    user: User = Depends(get_current_user),
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> AssistantResponse:
    return await controller.get_assistant(user=user)


@router.get("/sources", response_model=SourcesListResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_sources(
    request: Request,
    user: User = Depends(get_current_user),
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> SourcesListResponse:
    return await controller.list_sources(user=user)


@router.post("/sources", response_model=AddSourceResponse)
@limiter.limit(RATE_LIMIT_KNOWLEDGE_EMBED)
async def add_source(
    request: Request,
    file: UploadFile | None = File(default=None),
    text: str | None = Form(default=None),
    turnstile_token: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> AddSourceResponse:
    await verify_turnstile(turnstile_token, action=_ACTION_EMBED, remoteip=_remote_ip(request))
    return await controller.add_source(user=user, file=file, text=text)


@router.put("/sources/{source_id}", response_model=AddSourceResponse)
@limiter.limit(RATE_LIMIT_KNOWLEDGE_EMBED)
async def replace_source(
    request: Request,
    source_id: str,
    file: UploadFile | None = File(default=None),
    text: str | None = Form(default=None),
    turnstile_token: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> AddSourceResponse:
    await verify_turnstile(turnstile_token, action=_ACTION_EMBED, remoteip=_remote_ip(request))
    return await controller.replace_source(user=user, source_id=source_id, file=file, text=text)


@router.delete("/sources/{source_id}", response_model=AssistantResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def remove_source(
    request: Request,
    source_id: str,
    user: User = Depends(get_current_user),
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> AssistantResponse:
    return await controller.remove_source(user=user, source_id=source_id)


@router.put("/suggested-questions", response_model=SuggestedQuestionsResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def update_suggested_questions(
    request: Request,
    data: UpdateSuggestedQuestionsRequest,
    user: User = Depends(get_current_user),
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> SuggestedQuestionsResponse:
    return await controller.update_suggested_questions(user=user, questions=data.questions)


@router.put("/password", response_model=PasswordResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def set_password(
    request: Request,
    data: PasswordRequest,
    user: User = Depends(get_current_user),
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> PasswordResponse:
    return await controller.set_password(user=user, password=data.password)


@router.post("/link/regenerate", response_model=RegenerateLinkResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def regenerate_link(
    request: Request,
    user: User = Depends(get_current_user),
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> RegenerateLinkResponse:
    return await controller.regenerate_link(user=user)


# ── public: the ask surface (no account; the owner pays) ──
@router.get("/ask/{token}", response_model=RoomMetaResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def room_meta(
    request: Request,
    token: str,
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> RoomMetaResponse:
    return await controller.room_meta(token=token)


@router.post("/ask/{token}/unlock", response_model=UnlockResponse)
@limiter.limit(RATE_LIMIT_KNOWLEDGE_UNLOCK)
async def unlock(
    request: Request,
    token: str,
    data: UnlockRequest,
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> UnlockResponse:
    await verify_turnstile(data.turnstile_token, action=_ACTION_UNLOCK, remoteip=_remote_ip(request))
    return await controller.unlock(token=token, password=data.password)


@router.post("/ask/{token}")
@limiter.limit(RATE_LIMIT_KNOWLEDGE_ASK)
async def ask(
    request: Request,
    token: str,
    data: AskRequest,
    _: None = Depends(require_app_available),
    controller: KnowledgeAssistantController = Depends(get_knowledge_assistant_controller),
) -> StreamingResponse:
    """Streams the answer as text/event-stream (token frames then a terminal `done`). Turnstile is verified
    before any work; a locked room / unknown link still surfaces as a normal 401/404 (the controller prepares
    before constructing the stream)."""
    await verify_turnstile(data.turnstile_token, action=_ACTION_ASK, remoteip=_remote_ip(request))
    return await controller.ask(
        token=token,
        question=data.question,
        history=[turn.model_dump() for turn in data.history],
        room_pass=data.room_pass,
    )
