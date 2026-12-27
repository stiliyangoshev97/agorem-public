"""llm_usage — append-only ledger of every Claude model call.

One row per guarded call, written from `core/llm_budget` (the cost-guard entry point), NOT a feature.
It is the auditable counterpart of `credit_transactions` but for raw model spend: the daily Redis
spend counter reconciles against `sum(cost_cents) where created_at::date = today`. `cost_cents` is an
integer euro-cent ESTIMATE (never a float, distinct from user-facing credits); it is 0 for the
subscription/fake transports (no API spend) and for blocked calls. IPs are stored HASHED only
(GDPR-minimal); `user_id` is nullable + ON DELETE SET NULL so erasing a user keeps the spend stat
without the PII link; `session_id` is a loose correlation id (a diagnostic session id or an ephemeral
chat token), NOT a foreign key.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDMixin

LLM_USAGE_STATUSES = ("ok", "blocked_budget", "blocked_killswitch", "error")


class LlmUsage(UUIDMixin, Base):
    __tablename__ = "llm_usage"
    __table_args__ = (
        CheckConstraint(
            "status in ('ok','blocked_budget','blocked_killswitch','error')",
            name="llm_usage_status_valid",
        ),
        Index("ix_llm_usage_created", "created_at"),
        Index("ix_llm_usage_feature_created", "feature", "created_at"),
        Index("ix_llm_usage_user", "user_id"),
    )

    feature: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    call_site: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    cost_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="ok", server_default="ok")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
