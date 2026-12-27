"""Pydantic v2 request/response models for AI Agreements (every field capped; extra forbidden).

Two plain steps: Scan (the paid contract reading) then Sign (place a real signature on the document).
The evaluation `result` is the structured display schema the contract_review agent assembles; it is
returned and stored verbatim (validated as content by the agent + the voice gate, never re-shaped at the
HTTP layer). The operator-only 0-100 balance number is never part of any response. The sign request
carries only small data (the signer name, the placements as fractions of the page, and a signature PNG);
the browser never sends PDF bytes (the server owns + freezes the document).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

from app.features.agreements.agreements_schemas import SignatureRecord

SignerName = Annotated[str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)]
# Base64 of a PNG, generously capped at the string layer; the decoded-byte + dimension caps are the
# operator-tunable business limits, enforced in the service against app_settings.
SignaturePng = Annotated[str, StringConstraints(min_length=1, max_length=1_000_000)]

_BOUNDS_EPSILON = 1e-6


# ── scan (the paid step) ──
class ScanResponse(BaseModel):
    evaluation_id: str
    status: Literal["succeeded", "failed"]
    filename: str
    page_count: int
    result: dict[str, Any]


class EvaluationSummary(BaseModel):
    id: str
    filename: str | None = None
    detected_type: str | None = None
    overall_band: str | None = None
    signed: bool = False
    created_at: datetime


class EvaluationsListResponse(BaseModel):
    evaluations: list[EvaluationSummary]
    has_more: bool = False


class SignCaps(BaseModel):
    """The operator-set sign limits, served so the signing UI enforces the SAME numbers the service does.
    Without them the client had no cap at all: a signer could place 27 marks against a limit of 10 and only
    learn of it from a rejected submit."""

    placements_max: int
    annotations_max: int
    annotation_text_max: int


class EvaluationDetailResponse(BaseModel):
    evaluation: dict[str, Any]
    can_sign: bool
    sign_caps: SignCaps


# ── sign (the free step: a real signature placed on the document) ──
class Placement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(ge=0)
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(gt=0.0, le=1.0)
    h: float = Field(gt=0.0, le=1.0)

    @model_validator(mode="after")
    def _within_page(self) -> "Placement":
        if self.x + self.w > 1.0 + _BOUNDS_EPSILON or self.y + self.h > 1.0 + _BOUNDS_EPSILON:
            raise ValueError("a placement must sit within the page")
        return self


class Annotation(Placement):
    """A free-text note the signer types and places on the page (same coordinate contract as a signature
    placement, plus the text). The per-note character cap + count cap are operator-tunable and enforced in
    the service against app_settings; the string cap here is a generous backstop."""

    text: Annotated[str, StringConstraints(min_length=1, max_length=2000, strip_whitespace=True)]


# Schema-layer backstops: a cheap guard against an abusive payload, deliberately far ABOVE any operator cap
# (`aiagreements_placements_max`, `aiagreements_annotations_max`) so the SERVICE is what a real signer meets,
# with its own plain message. These were 20 and 50: literals sitting beside a tunable setting, so raising the
# operator cap past them would have silently failed, and a signer with 27 marks was refused by Pydantic rather
# than by the service. `tests/test_sign_caps.py` pins backstop > operator cap.
PLACEMENTS_BACKSTOP = 200
ANNOTATIONS_BACKSTOP = 200


class SignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signer_name: SignerName
    signature_png: SignaturePng  # base64 PNG; decoded + dimension caps enforced in the service
    placements: list[Placement] = Field(min_length=1, max_length=PLACEMENTS_BACKSTOP)
    annotations: list[Annotation] = Field(default_factory=list, max_length=ANNOTATIONS_BACKSTOP)


class SendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_emails: list[EmailStr] = Field(min_length=1, max_length=10)  # SPEC cap; the service also enforces aiagreements_send_recipients_max (default 10)


class SendResponse(BaseModel):
    sent: int


# ── documents (the quiet 'your documents' list) ──
class DocumentItem(BaseModel):
    agreement_id: str
    filename: str
    signed_at: datetime | None = None
    download_url: str | None = None
    sent: bool = False  # the executed copy has already been emailed (the one-time send is used up)
    sent_at: datetime | None = None  # when the one-time executed-copy send happened (null until sent)
    sent_to: list[str] = []  # who the executed copy was emailed to (the one-time send)
    signature_record: SignatureRecord | None = None  # the in-app eIDAS evidence (no longer on the document)


class DocumentsListResponse(BaseModel):
    documents: list[DocumentItem]
    has_more: bool = False
