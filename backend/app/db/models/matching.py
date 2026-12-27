"""Matching ORM: the user_product_match cache the matcher writes.

One row per matched (user_id, product_id): a row's presence means the product fit the owner's latest
business picture (`fits` is always written true). Written by the matching service on diagnostic
completion and on product add/change; reads are ownership-scoped. Rows cascade-delete with the user or
the product; `source_session_id` nulls out if the originating diagnostic is erased.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class UserProductMatch(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "user_product_match"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_user_product_match_user_product"),
        Index("ix_user_product_match_user", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    # A row's presence means the product fit; `fits` is always written true (kept for the read-path semantics).
    fits: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_session_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("diagnostic_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
