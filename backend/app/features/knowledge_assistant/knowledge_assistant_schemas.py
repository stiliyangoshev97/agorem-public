"""Pydantic request/response schemas for the Knowledge Assistant. Requests forbid extra fields and cap
every string; the public ask shapes never echo stored content beyond the answer. Length caps here are
generous outer bounds; the service enforces the operator-set app_settings caps (the source of truth)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Outer schema bounds (the service enforces the real operator-set caps; these only bound payload size).
_QUESTION_MAX = 4000
_HISTORY_MAX = 20
_PASSWORD_MAX = 512
_PASTE_MAX = 200_000
_SUGGESTED_TEXT_MAX = 500  # outer bound; the service applies knowledge_suggested_question_max_chars
_SUGGESTED_MAX = 6  # hard cap on the list (owner-curated)


# ── owner views ──
class SuggestedQuestion(BaseModel):
    text: str
    active: bool


class AssistantView(BaseModel):
    id: str
    share_url: str
    password_set: bool
    suggested_questions: list[SuggestedQuestion]
    sources_count: int
    total_chars: int
    available: bool


class CapsView(BaseModel):
    sources_max: int
    total_chars_max: int
    source_max_bytes: int
    source_max_chars: int
    paste_max_chars: int


class CostsView(BaseModel):
    """Per-action credit costs (from app_settings) so the owner page can show them up front."""

    question_credits: int
    source_credits: int


class AssistantResponse(BaseModel):
    assistant: AssistantView
    caps: CapsView
    costs: CostsView


class SourceItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: str
    filename: str | None
    chars: int
    created_at: datetime


class SourcesListResponse(BaseModel):
    sources: list[SourceItem]


class AddSourceResponse(BaseModel):
    source: SourceItem
    charged_credits: int
    assistant: AssistantView


# ── owner mutations ──
class PasteSourceRequest(BaseModel):
    """Used only to validate the pasted-text body shape when no file is provided (the route is multipart)."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=_PASTE_MAX)


class SuggestedQuestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=_SUGGESTED_TEXT_MAX)
    active: bool = True


class UpdateSuggestedQuestionsRequest(BaseModel):
    """Replace the whole curated list. Over 6 items is a 422; the service sanitises + de-dashes + caps each
    text and drops any that strip to empty."""

    model_config = ConfigDict(extra="forbid")

    questions: list[SuggestedQuestionIn] = Field(default_factory=list, max_length=_SUGGESTED_MAX)


class SuggestedQuestionsResponse(BaseModel):
    suggested_questions: list[SuggestedQuestion]


class PasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str | None = Field(default=None, max_length=_PASSWORD_MAX)


class PasswordResponse(BaseModel):
    password_set: bool


class RegenerateLinkResponse(BaseModel):
    share_url: str


# ── public ask surface ──
class RoomMetaResponse(BaseModel):
    password_required: bool
    available: bool
    suggested_questions: list[str]


class UnlockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=_PASSWORD_MAX)
    turnstile_token: str | None = Field(default=None, max_length=4000)


class UnlockResponse(BaseModel):
    room_pass: str
    suggested_questions: list[str]


class AskHistoryTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["asker", "assistant"]
    content: str = Field(min_length=1, max_length=_QUESTION_MAX)


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=_QUESTION_MAX)
    history: list[AskHistoryTurn] = Field(default_factory=list, max_length=_HISTORY_MAX)
    room_pass: str | None = Field(default=None, max_length=2000)
    turnstile_token: str | None = Field(default=None, max_length=4000)


# The ask response is a streamed text/event-stream (token frames then a terminal `done`), not a JSON body.
