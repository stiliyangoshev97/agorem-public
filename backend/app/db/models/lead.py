"""Operator overlay over a diagnostic session: a contacted flag + one editable private note (`leads`).

A `Lead` is the operator's thin per-diagnostic follow-up layer on top of a `diagnostic_sessions` row
(1:1, cascade): whether he has contacted the client about that diagnostic, and a single editable private
note (rendered as plain text in /admin, never shown to the client). Its absence means not contacted and no
note; it is materialised lazily on the first operator write.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Text, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class Lead(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "leads"

    session_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    contacted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)  # length-capped + sanitised in the service
