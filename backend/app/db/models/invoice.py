"""Invoices to Spreadsheet: stacks, document reads, and confirmed rows (the document-to-data product).

A `InvoiceStack` is the unit of work: one running spreadsheet + one remembered column `template` +
one purpose. An `InvoiceRead` is one charged AI extraction of a single document (PDF or photo) read by
Claude vision; it holds the candidate field values in `extracted` (pre-confirm) and mirrors a product run
lifecycle (charge-then-execute-then-settle: created `pending`, charged + flipped `running` in one tx, then
settled `succeeded`/`failed`; a failed read STAYS CHARGED, the drain-protection principle, no credit-back).
An `InvoiceRow` is one confirmed row appended to the stack's running sheet (the ledger), keyed by the
template's column keys. Reads carry a `product_id`/`product_slug` snapshot (the 0041 pattern) so My Products
survives a rename or delete.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class InvoiceStack(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "invoice_stacks"
    __table_args__ = (Index("ix_invoice_stacks_user_updated", "user_id", "updated_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # Ordered list of {key, label, type in (text,number,date,currency)}; empty until the first confirm.
    template: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    rows_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    # The last destructive post-save edit (a row delete or a cell edit), so the owner can undo ONE step
    # ({action, row_id, prior_data, ordinal}); null when there is nothing to undo. Not version history.
    undo_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    # The LAST email send of the sheet (when + the recipient list), surfaced as a calm "last sent to X on Y"
    # line. The last send only (overwritten each send), not a growing log; null until the first send.
    last_emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_emailed_to: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)


class InvoiceRead(UUIDMixin, Base):
    __tablename__ = "invoice_reads"
    __table_args__ = (
        CheckConstraint("kind in ('pdf','image')", name="invoice_reads_kind_valid"),
        CheckConstraint(
            "status in ('pending','running','succeeded','failed')",
            name="invoice_reads_status_valid",
        ),
        Index("ix_invoice_reads_stack_batch", "stack_id", "batch_id"),
        Index("ix_invoice_reads_status", "status"),
        Index("ix_invoice_reads_user_created", "user_id", "created_at"),
    )

    stack_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("invoice_stacks.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)  # groups one drop
    filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)  # pdf | image
    # The verified, prepared document bytes (a PDF, or a downscaled JPEG photo), held only for the batch's
    # review window so the read + an add-field re-read can run; nulled on confirm and by the retention sweep.
    # Never rendered as active content; only builds the vision content block.
    source_bytes: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending", server_default="pending")
    # The candidate row from this read: field values, null until succeeded (honest blanks where not found).
    extracted: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    cost_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    credit_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("credit_transactions.id", ondelete="SET NULL"), nullable=True
    )
    # The catalogue row this read belongs to (the 0041 pattern): a link by id plus a stable slug snapshot
    # that survives a product rename/delete (product_id nulls via ON DELETE SET NULL).
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    product_slug: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InvoiceRow(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "invoice_rows"
    __table_args__ = (Index("ix_invoice_rows_stack_ordinal", "stack_id", "ordinal"),)

    stack_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("invoice_stacks.id", ondelete="CASCADE"), nullable=False
    )
    source_read_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("invoice_reads.id", ondelete="SET NULL"), nullable=True
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    # Confirmed cell values keyed by the template column key (verbatim document data).
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
