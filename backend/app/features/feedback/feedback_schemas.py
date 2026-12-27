"""Pydantic v2 request/response models for the client feedback channel (capped; extra forbidden).

The message is the client's own plain text: capped here, sanitised in the service, never de-dashed (it is
not Agorem's voice). `useful` is the optional yes/no, valid only on a `feedback` submission.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

FeedbackKind = Literal["feedback", "problem"]
MessageText = Annotated[str, StringConstraints(min_length=1, max_length=2000, strip_whitespace=True)]
SlugText = Annotated[str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)]


class FeedbackCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_slug: SlugText
    kind: FeedbackKind
    useful: bool | None = None
    message: MessageText

    @model_validator(mode="after")
    def _useful_only_on_feedback(self) -> "FeedbackCreateRequest":
        if self.useful is not None and self.kind != "feedback":
            raise ValueError("useful is only valid for feedback")
        return self


class FeedbackCreateResponse(BaseModel):
    id: str
