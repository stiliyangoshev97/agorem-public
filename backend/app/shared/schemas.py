"""Cross-feature Pydantic schemas (generic envelopes shared by many features)."""

from __future__ import annotations

from pydantic import BaseModel


class MessageResponse(BaseModel):
    """A simple {"message": "..."} response."""

    message: str


class HealthResponse(BaseModel):
    status: str
