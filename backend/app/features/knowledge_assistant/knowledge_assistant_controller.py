"""HTTP mapping for the Knowledge Assistant: drive the service, shape responses. No business logic.

The service raises the typed AppExceptions (402 insufficient credits, 401 room locked / wrong password,
404 unknown link / cross-user, 409 not live / caps / embed failure, 422 bad input), mapped to clean JSON.
"""

from __future__ import annotations

from fastapi import UploadFile
from fastapi.responses import StreamingResponse

from app.db.models.user import User
from app.features.knowledge_assistant import knowledge_assistant_schemas as s
from app.features.knowledge_assistant.knowledge_assistant_service import KnowledgeAssistantService

_SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


class KnowledgeAssistantController:
    def __init__(self, service: KnowledgeAssistantService) -> None:
        self._service = service

    # ── owner ──
    async def get_assistant(self, *, user: User) -> s.AssistantResponse:
        return await self._service.get_assistant(user=user)

    async def list_sources(self, *, user: User) -> s.SourcesListResponse:
        return await self._service.list_sources(user=user)

    async def add_source(
        self, *, user: User, file: UploadFile | None, text: str | None
    ) -> s.AddSourceResponse:
        return await self._service.add_source(user=user, file=file, text=text)

    async def replace_source(
        self, *, user: User, source_id: str, file: UploadFile | None, text: str | None
    ) -> s.AddSourceResponse:
        return await self._service.replace_source(user=user, source_id=source_id, file=file, text=text)

    async def remove_source(self, *, user: User, source_id: str) -> s.AssistantResponse:
        return await self._service.remove_source(user=user, source_id=source_id)

    async def update_suggested_questions(
        self, *, user: User, questions: list[s.SuggestedQuestionIn]
    ) -> s.SuggestedQuestionsResponse:
        return await self._service.update_suggested_questions(user=user, questions=questions)

    async def set_password(self, *, user: User, password: str | None) -> s.PasswordResponse:
        return await self._service.set_password(user=user, password=password)

    async def regenerate_link(self, *, user: User) -> s.RegenerateLinkResponse:
        return await self._service.regenerate_link(user=user)

    # ── public ──
    async def room_meta(self, *, token: str) -> s.RoomMetaResponse:
        return await self._service.room_meta(token=token)

    async def unlock(self, *, token: str, password: str) -> s.UnlockResponse:
        return await self._service.unlock(token=token, password=password)

    async def ask(
        self, *, token: str, question: str, history: list[dict], room_pass: str | None
    ) -> StreamingResponse:
        """Prepare (resolve + gate + charge + spawn the answer task) BEFORE the response, so 401/404 surface
        as normal errors, then stream the answer as text/event-stream."""
        prepared = await self._service.ask_prepare(
            token=token, question=question, history=history, room_pass=room_pass
        )
        return StreamingResponse(
            self._service.stream_answer_frames(prepared),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )
