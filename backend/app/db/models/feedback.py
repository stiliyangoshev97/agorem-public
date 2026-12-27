"""Product feedback & problem reports: a client's short, plain-text note about a product.

One combined channel, two kinds: `feedback` (how a product went, prompted after real use, may carry an
optional `useful` yes/no) and `problem` (an always-available report that something is broken). The
message is the client's own words: sanitised + length-capped, never de-dashed, never AI-touched. The
operator reads these in /admin and marks each `viewed`. `product_slug` is a stable snapshot so the item
stays attributable even after the product row is gone (`product_id` then nulls via ON DELETE SET NULL).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Text, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class ProductFeedback(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "product_feedback"
    __table_args__ = (
        CheckConstraint("kind in ('feedback','problem')", name="product_feedback_kind_valid"),
        Index("ix_product_feedback_created", text("created_at DESC")),
        Index(
            "ix_product_feedback_unviewed",
            text("created_at DESC"),
            postgresql_where=text("viewed = false"),
        ),
        Index("ix_product_feedback_user_product", "user_id", "product_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # Resolved from the slug at submit; nulled (not deleted) if the product row is later removed.
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    product_slug: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    useful: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # only set for kind='feedback'
    message: Mapped[str] = mapped_column(Text, nullable=False)
    viewed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
