"""Pydantic v2 request/response models for Agreements (every field capped; extra forbidden).

The view response is token-addressed and public-by-token: it returns the frozen document only for a
signable (`sent`, not expired) or already-`signed` agreement; for `void`/`expired` it returns only the
status so the frontend shows a calm "no longer valid" screen without revealing the document.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

SignerName = Annotated[str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)]


class SignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signer_name: SignerName


class AgreementView(BaseModel):
    """What the public sign page renders. document_html/title are present only when readable.

    `source` tells the frontend how to display: 'html' renders the frozen body; 'upload' embeds the
    canonical PDF (fetched by token), which is never rendered as HTML.
    """

    status: Literal["sent", "partially_signed", "signed", "void", "expired"]
    recipient_email: str | None = None
    title: str | None = None
    document_html: str | None = None
    source: str | None = None
    signed_at: datetime | None = None
    download_url: str | None = None


class SignResponse(BaseModel):
    status: Literal["signed", "partially_signed"]
    download_url: str | None = None
    agreement_id: str | None = None  # set on the AI Agreements product path (the owner's signed document)


class SignatureRecord(BaseModel):
    """The eIDAS evidence shown in-app as a calm Signature record (built from the immutable
    agreement_signatures row). It is no longer appended to the signed document, which stays clean
    (2026-06-20); this is where a party reads the verified email, date, and document fingerprint."""

    signer_name: str
    signer_email: str
    signed_at: datetime
    fingerprint: str  # the document SHA-256 actually signed, grouped into 8-char runs for calm display
    note: str         # the fixed simple-electronic-signature (eIDAS) line


class AccountAgreement(BaseModel):
    id: str
    title: str
    status: str
    signed_at: datetime | None = None
    download_url: str | None = None
    sent: bool = False  # the executed copy has already been emailed once (the one-time send is used up)
    sent_at: datetime | None = None  # when the one-time executed-copy send happened (null until sent)
    sent_to: list[str] = []  # who the executed copy was emailed to (the one-time send; owner-only delivery record)
    signature_record: SignatureRecord | None = None  # present for a signed agreement (the in-app eIDAS evidence)


class AgreementsListResponse(BaseModel):
    agreements: list[AccountAgreement]


class IssueResult(BaseModel):
    """Returned by the shared issue() service (used by the admin feature + the issue script)."""

    id: str
    status: str
    sign_url: str = Field(description="The single-use sign link emailed to the recipient")
