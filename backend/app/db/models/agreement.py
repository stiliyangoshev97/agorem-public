"""Agreements & e-signing: a frozen, hashable document and its immutable eIDAS signature evidence.

An `Agreement` freezes a canonical signable artifact (PDF bytes + `canonical_pdf_sha256`) at issue and
never changes it. `document_html` is the authoring/preview representation for operator-authored
documents (null for uploaded PDFs); the hashed, signed, evidence-bound thing is always the canonical
PDF. The single-use, time-limited sign token is stored ONLY as a bcrypt hash (`sign_token_hash`); the
raw token is `<agreement_id>.<secret>` (the id selects the row, the secret is bcrypt-verified). An
`AgreementSignature` is the immutable evidence bundle written once per signer (up to two,
role-derived): the verified signer email, the typed name, the frozen hash actually signed, the
timestamp, and supporting ip/UA. Signed agreements are terminal, never edited, never re-signed.

The engine is generalised in place (no fork) by the AI Agreements pass: an owner can self-issue via the
product, the operator issues via the back-office, and both call the SAME service. The shipped
single-signature operator path stays byte-identical (defaults: required_signers=1, source='html').
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import CITEXT, INET, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin

# Lifecycle: draft -> sent -> (partially_signed, only when required_signers=2) -> signed (terminal) | void.
DRAFT = "draft"
SENT = "sent"
PARTIALLY_SIGNED = "partially_signed"
SIGNED = "signed"
VOID = "void"

# Source of the canonical artifact + the two signer roles.
SOURCE_HTML = "html"
SOURCE_UPLOAD = "upload"
ROLE_OWNER = "owner"
ROLE_COUNTERPARTY = "counterparty"


class Agreement(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "agreements"
    __table_args__ = (
        CheckConstraint(
            "status in ('draft','sent','partially_signed','signed','void')",
            name="agreements_status_valid",
        ),
        CheckConstraint("required_signers in (1, 2)", name="agreements_required_signers_valid"),
        CheckConstraint("source in ('html', 'upload')", name="agreements_source_valid"),
        Index("ix_agreements_user_created", "user_id", "created_at"),
        Index("ix_agreements_recipient_status", "recipient_email", "status"),
        Index("ix_agreements_issuer_created", "issuer_user_id", "created_at"),
    )

    # Linked at sign (the verified signer's account), or at issue if the recipient already has one.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # The owner who self-issued (null for the operator back-office path).
    issuer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    recipient_email: Mapped[str] = mapped_column(CITEXT, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False, default=SOURCE_HTML, server_default=SOURCE_HTML)
    required_signers: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1, server_default="1")
    document_html: Mapped[str | None] = mapped_column(Text, nullable=True)  # authoring repr (null for uploads)
    document_sha256: Mapped[str] = mapped_column(Text, nullable=False)  # legacy HTML hash (kept for old rows)
    source_pdf: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)  # the canonical signable bytes
    canonical_pdf_sha256: Mapped[str | None] = mapped_column(Text, nullable=True)  # hash of source_pdf
    status: Mapped[str] = mapped_column(Text, nullable=False, default=DRAFT, server_default=DRAFT)
    sign_token_hash: Mapped[str | None] = mapped_column(Text, nullable=True)  # bcrypt hash of the link secret
    # The AI Agreements scan a signed PDF came from (trace; SET NULL if the reading is purged).
    evaluation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("contract_evaluations.id", ondelete="SET NULL"), nullable=True
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # (0064) recipients of the one-time executed-copy send; null until sent. An owner-only delivery
    # record, separate from the immutable eIDAS signing evidence on agreement_signatures.
    sent_to: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgreementSignature(UUIDMixin, Base):
    """The immutable eIDAS evidence row. One per (agreement, role), written once at signing, never edited."""

    __tablename__ = "agreement_signatures"
    __table_args__ = (
        CheckConstraint("signer_role in ('owner', 'counterparty')", name="agreement_signatures_role_valid"),
        UniqueConstraint("agreement_id", "signer_role", name="uq_agreement_signatures_role"),
    )

    agreement_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("agreements.id", ondelete="RESTRICT"),
        nullable=False,
    )
    signer_role: Mapped[str] = mapped_column(Text, nullable=False)  # owner | counterparty (composite-unique)
    signer_email: Mapped[str] = mapped_column(CITEXT, nullable=False)  # verified email at sign time
    signer_name: Mapped[str] = mapped_column(Text, nullable=False)  # the typed name
    document_sha256: Mapped[str] = mapped_column(Text, nullable=False)  # the frozen version actually signed
    # The placed-signature geometry + image (a PDF placed signature). FROZEN write-once (set once at
    # sign, never updated). Null for legacy/operator typed-name HTML rows. placements: [{page,x,y,w,h} in 0..1].
    placements: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    signature_png: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    # The signer's own free-text notes placed on the document (a date, a printed name, a reference): a
    # list of {text, page, x, y, w, h}. FROZEN write-once with the signature. Null or [] when none; null
    # for HTML rows. The app auto-fills nothing; the signer types every character.
    annotations: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    signed_pdf_path: Mapped[str | None] = mapped_column(Text, nullable=True)  # null at MVP (PDF rendered on demand)
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
