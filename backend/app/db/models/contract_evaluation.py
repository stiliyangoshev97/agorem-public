"""ContractEvaluation — one owner-scoped, credit-charged contract-review result (the AI Agreements eval).

The brought-in document (uploaded PDF bytes or pasted text) is read by the `contract_review` agent and
scored deterministically; the full structured display schema is frozen in `result` so re-opening it is a
free re-display (no recompute), deterministic per document. `balance_score` (0-100) is OPERATOR-ONLY and
is never serialised to a client. The lifecycle mirrors a product run (charge-then-execute-then-settle):
a row is created `pending`, charged + flipped to `running` in one transaction, then settled `succeeded`
or (on a system failure that delivered nothing) `failed` + credit-backed. The boot sweep recovers a row
stranded in `pending`/`running`.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, LargeBinary, SmallInteger, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ContractEvaluation(Base):
    __tablename__ = "contract_evaluations"
    __table_args__ = (
        CheckConstraint("source in ('upload')", name="contract_evaluations_source_valid"),
        CheckConstraint(
            "status in ('pending', 'running', 'succeeded', 'failed')",
            name="contract_evaluations_status_valid",
        ),
        Index("ix_contract_evaluations_user_created", "user_id", "created_at"),
        Index("ix_contract_evaluations_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(Text, nullable=False)  # upload (paste removed in the Scan->Sign redesign)
    filename: Mapped[str | None] = mapped_column(Text, nullable=True)  # original upload filename, for the lists
    source_pdf: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    source_sha256: Mapped[str | None] = mapped_column(Text, nullable=True)
    detected_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    overall_band: Mapped[str | None] = mapped_column(Text, nullable=True)
    balance_score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0-100, OPERATOR-ONLY
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)  # full display schema
    rubric_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending", server_default="pending")
    attempt: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default="0")
    cost_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    credit_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("credit_transactions.id", ondelete="SET NULL"), nullable=True
    )
    # The catalogue row this evaluation belongs to (the product_feedback pattern, 0041): a real link by id
    # so My Products + feedback never depend on a slug literal, plus a stable slug snapshot that survives a
    # product rename or deletion (product_id then nulls via ON DELETE SET NULL).
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    product_slug: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
