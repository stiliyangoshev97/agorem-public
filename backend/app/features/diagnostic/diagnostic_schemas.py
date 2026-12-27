"""Pydantic v2 request/response models for the diagnostic (every field capped; extra forbidden)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Answer = Annotated[str, StringConstraints(min_length=1, max_length=1500, strip_whitespace=True)]
Wish = Annotated[str, StringConstraints(min_length=1, max_length=1000, strip_whitespace=True)]  # SPEC §2a wish-box cap; required + non-empty (one-shot submit)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ── Requests ──
class StartDiagnosticRequest(_Strict):
    # Verified server-side before the interview seeds its first question, so an automated visitor never
    # reaches a Claude call. Optional in the model because dev runs with no TURNSTILE_SECRET_KEY and the
    # check bypasses; in production a missing token is a 403 (`verify_turnstile` fails closed).
    turnstile_token: str | None = Field(default=None, max_length=4096)


class AnswerRequest(_Strict):
    answer: Answer


class WishRequest(_Strict):
    wish: Wish  # required + non-empty; an absent/empty/whitespace-only wish is a 422 before the service runs


# ── Responses ──
class StartResponse(BaseModel):
    # Identity-first (0.70.0): `cooldown` short-circuits a recent owner to his existing report, no interview.
    id: uuid.UUID  # the new in-progress session, or (on cooldown) the existing completed one to open
    status: str  # "in_progress" | "cooldown"
    question: str | None = None  # the first question (in_progress only)
    available_at: datetime | None = None  # when a new diagnostic unlocks (cooldown only)
    wish_submitted: bool = False  # cooldown only: the existing session already has a wish, so hide the box (survives reload)


class AnswerResponse(BaseModel):
    status: str
    question: str | None = None
    interview_complete: bool
    unclear: bool = False  # true ⇒ the answer was unintelligible; the same question is re-served (0.137.0)


class VerifyResponse(BaseModel):
    status: str
    verified: bool


class ActiveResponse(BaseModel):
    # Resume resolve (0.136.0): the owner's single non-terminal diagnostic, or active=false when none.
    active: bool
    id: uuid.UUID | None = None
    status: str | None = None  # "in_progress" | "awaiting_verification" | "verified"
    question: str | None = None  # the last unanswered question (in_progress only)
    wish_submitted: bool = False  # the resumable session already has a wish, so the report/cooldown screen hides the box


class ReportResponse(BaseModel):
    status: str
    report_md: str | None = None
    wish_submitted: bool = False  # the session already has a wish, so the report screen hides the box (survives reload)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: str
    content: str
    question_key: str | None = None
    sequence: int


class SessionResponse(BaseModel):
    id: uuid.UUID
    status: str
    verified: bool
    interview_complete: bool
    messages: list[MessageOut]
