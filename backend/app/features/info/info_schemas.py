"""Pydantic response models for the Info feature (the clickable Q&A)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class InfoQuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    question: str
    answer_md: str


class InfoQuestionsResponse(BaseModel):
    questions: list[InfoQuestionOut]
