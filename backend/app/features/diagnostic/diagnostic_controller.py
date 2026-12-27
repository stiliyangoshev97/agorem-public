"""HTTP mapping for the diagnostic: drive the service, shape responses, map the OTP error to 422."""

from __future__ import annotations

import json
import uuid

from fastapi.responses import StreamingResponse

from app.core.dependencies import AuthIdentity
from app.core.events import event_bus
from app.features.diagnostic.diagnostic_schemas import (
    ActiveResponse,
    AnswerResponse,
    MessageOut,
    ReportResponse,
    SessionResponse,
    StartDiagnosticRequest,
    StartResponse,
    VerifyResponse,
)
from app.features.diagnostic.diagnostic_service import (
    TERMINAL_EVENTS,
    DiagnosticService,
)
from app.db.models.diagnostic import (
    STATUS_AWAITING_VERIFICATION,
    STATUS_COMPLETED,
    STATUS_VERIFIED,
)

_SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


def _sse(event_type: str, payload: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(payload)}\n\n"


class DiagnosticController:
    def __init__(self, service: DiagnosticService) -> None:
        self._service = service

    async def start(self, data: StartDiagnosticRequest, *, identity: AuthIdentity) -> StartResponse:
        result = await self._service.start(user_id=identity.id, email=identity.email)
        if result.cooldown_session_id is not None:
            return StartResponse(
                id=result.cooldown_session_id,
                status="cooldown",
                available_at=result.available_at,
                wish_submitted=result.cooldown_wish_submitted,
            )
        return StartResponse(id=result.session.id, status=result.session.status, question=result.question)

    async def answer(
        self, session_id: uuid.UUID, answer: str, *, identity: AuthIdentity
    ) -> AnswerResponse:
        status, question, complete, unclear = await self._service.answer(
            session_id=session_id, user_id=identity.id, answer=answer
        )
        return AnswerResponse(
            status=status, question=question, interview_complete=complete, unclear=unclear
        )

    async def verify(self, session_id: uuid.UUID, *, identity: AuthIdentity) -> VerifyResponse:
        status, verified = await self._service.verify(session_id=session_id, current_user=identity)
        return VerifyResponse(status=status, verified=verified)

    async def active(self, *, identity: AuthIdentity) -> ActiveResponse:
        result = await self._service.get_active(user_id=identity.id)
        if result.session is None:
            return ActiveResponse(active=False)
        return ActiveResponse(
            active=True,
            id=result.session.id,
            status=result.session.status,
            question=result.question,
            wish_submitted=result.session.wish_box is not None,
        )

    async def wish(self, session_id: uuid.UUID, wish: str, *, identity: AuthIdentity) -> None:
        await self._service.wish(session_id=session_id, user_id=identity.id, wish=wish)

    async def get(self, session_id: uuid.UUID) -> SessionResponse:
        session = await self._service.get(session_id=session_id)
        verified = session.status in (STATUS_VERIFIED, STATUS_COMPLETED)
        interview_complete = session.status in (STATUS_AWAITING_VERIFICATION, STATUS_VERIFIED, STATUS_COMPLETED)
        return SessionResponse(
            id=session.id,
            status=session.status,
            verified=verified,
            interview_complete=interview_complete,
            messages=[MessageOut.model_validate(m) for m in session.messages],
        )

    async def get_report(self, session_id: uuid.UUID) -> ReportResponse:
        status, report_md, wish_submitted = await self._service.get_report(session_id=session_id)
        return ReportResponse(status=status, report_md=report_md, wish_submitted=wish_submitted)

    async def events(self, session_id: uuid.UUID) -> StreamingResponse:
        completed_payload = await self._service.stream_setup(session_id=session_id)

        async def generator():
            if completed_payload is not None:  # already done: one terminal event, then close
                yield _sse("report_ready", completed_payload)
                return
            async for chunk in event_bus.stream(session_id, TERMINAL_EVENTS):
                yield chunk

        return StreamingResponse(generator(), media_type="text/event-stream", headers=_SSE_HEADERS)
