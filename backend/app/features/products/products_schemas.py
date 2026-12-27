"""Pydantic request/response models for Products. Everything client-facing is priced in CREDITS."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Hard total cap on a run's input payload (8000-char total), backing the per-field caps.
_MAX_INPUT_CHARS = 8000


class ProductSummary(BaseModel):
    slug: str
    title: str
    what: str
    who: str
    cost_credits: int = Field(ge=0)
    active: bool = True
    # 'draft' | 'coming_soon' | 'beta' | 'live' | 'maintenance' (draft never reaches a non-operator).
    status: str = "live"
    runnable: bool = True     # false for a non-runnable product for this caller (visible, non-runnable)


class ProductsResponse(BaseModel):
    products: list[ProductSummary]
    has_more: bool = False


class ProductDetail(BaseModel):
    slug: str
    title: str
    what: str
    who: str
    cost_credits: int = Field(ge=0)
    input_schema: dict[str, Any]
    status: str = "live"
    runnable: bool = True
    # Operator's coming-soon/maintenance message; null when runnable or none set
    # (the frontend then falls back to its generic copy).
    notice: str | None = None


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _cap_total_size(self) -> "RunRequest":
        if len(json.dumps(self.input, ensure_ascii=False)) > _MAX_INPUT_CHARS:
            raise ValueError("input too large")
        return self


class RunResponse(BaseModel):
    run_id: str
    status: str
    cost_credits: int
    output: dict[str, Any] | None = None
    error: str | None = None


class ProductRunOut(BaseModel):
    run_id: str
    product_slug: str
    status: str
    cost_credits: int
    output: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class RunsResponse(BaseModel):
    runs: list[ProductRunOut]
