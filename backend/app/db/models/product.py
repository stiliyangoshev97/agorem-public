"""Products & runs: the registry of productized automations and the per-run lifecycle records.

A `Product` is registry-as-data: localized `content`, a `pricing` model, and an `input_schema` the
frontend renders. A `ProductRun` is one execution by one user, charged in credits; its `cost_credits`
is computed server-side and the spend is linked via `credit_transaction_id`. Runs are ownership-scoped.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class Product(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(
            "status in ('draft','coming_soon','beta','live','maintenance')",
            name="products_status_valid",
        ),
    )

    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # { en:{title,what,who}, it:{...} }
    pricing: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # { type:'flat', credits:N }
    input_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # field descriptors for the run form
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    # Operator-managed lifecycle gate (orthogonal to is_active; identity-based, not env): draft (invisible to
    # non-operators) / coming_soon (visible, non-runnable) / beta (runnable only by beta_emails) / live (all) /
    # maintenance (visible, non-runnable, shows the operator's reason). Set from /admin at runtime.
    status: Mapped[str] = mapped_column(Text, nullable=False, default="live", server_default=text("'live'"))
    # Lowercased tester emails; only consulted when status='beta'. Operator-managed via /admin.
    beta_emails: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    # Operator-written client-facing copy: { coming_soon:{en,it}, maintenance:{en,it} }, each side optional.
    lifecycle_messages: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    # Operator-authored work tags for Matching: 1 to 3 plain-language descriptors of the work this product
    # handles (e.g. ["reading a contract or agreement before signing it"]). The grounded matcher reads these.
    match_tags: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )


class ProductRun(UUIDMixin, Base):
    __tablename__ = "product_runs"
    __table_args__ = (
        CheckConstraint(
            "status in ('pending','running','succeeded','failed')", name="product_runs_status_valid"
        ),
        Index("ix_product_runs_user_created", "user_id", "created_at"),
        Index("ix_product_runs_product", "product_id"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    input: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending", server_default="pending")
    cost_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    credit_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("credit_transactions.id", ondelete="SET NULL"), nullable=True
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
