"""Diagnostic ORM: a session (the shared business picture + matched-product report) and its messages.

`shared_memory` and `covered_topics` are the agents' evolving state, persisted verbatim as JSONB so
Stiliyan reads exactly what the agents reasoned over. A signed-out visitor has a null user_id; the
email is captured only at verification. Messages cascade-delete with the session.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import CITEXT, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin

# Lifecycle states + the four verdicts (shared with schemas/service).
STATUS_IN_PROGRESS = "in_progress"
STATUS_AWAITING_VERIFICATION = "awaiting_verification"
STATUS_VERIFIED = "verified"
STATUS_COMPLETED = "completed"
STATUS_ABANDONED = "abandoned"
STATUSES = (
    STATUS_IN_PROGRESS,
    STATUS_AWAITING_VERIFICATION,
    STATUS_VERIFIED,
    STATUS_COMPLETED,
    STATUS_ABANDONED,
)
# Moderation flag (queryable): set when the moderation pass deems the final business picture genuinely
# illegal/abusive. Kept so /admin can surface + filter flagged sessions.
MODERATION_FLAG_ILLEGAL = "illegal"


class DiagnosticSession(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "diagnostic_sessions"
    __table_args__ = (
        CheckConstraint(
            "status in ('in_progress','awaiting_verification','verified','completed','abandoned')",
            name="diagnostic_sessions_status_valid",
        ),
        CheckConstraint(
            "moderation_flag is null or moderation_flag in ('illegal')",
            name="diagnostic_sessions_moderation_flag_valid",
        ),
        Index("ix_diagnostic_sessions_status_updated", "status", "updated_at"),
        # Verify-time same-email lookup for the soft re-run cooldown (Feature 4.1).
        Index("ix_diagnostic_sessions_email_status_completed", "email", "status", "completed_at"),
        # /admin "flagged" filter: only the few flagged sessions are indexed.
        Index(
            "ix_diagnostic_sessions_flagged",
            "moderation_flag",
            postgresql_where=text("moderation_flag IS NOT NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    email: Mapped[str | None] = mapped_column(CITEXT, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=STATUS_IN_PROGRESS, server_default=STATUS_IN_PROGRESS
    )
    shared_memory: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    covered_topics: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    # Consecutive unintelligible answers (0.137.0): incremented when an answer is gibberish, reset to 0 on
    # a clear one; reaching diagnostic_unclear_strike_limit forces the run complete (then the 14-day cooldown).
    unclear_strikes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    # Set to 'illegal' when the moderation pass flags the final picture. Findable + filterable in /admin.
    moderation_flag: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Deterministically assembled at `completed` (matched products' approved copy + fixed copy, or the
    # fixed no-fit line); never AI-generated prose. Used by the email + PDF.
    report_md: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Normalised name + sector + core activity, set at `completed` (generated and re-served paths);
    # the next diagnostic from the same email matches against it for the soft re-run cooldown.
    business_fingerprint: Mapped[str | None] = mapped_column(Text, nullable=True)
    wish_box: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    messages: Mapped[list["DiagnosticMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="DiagnosticMessage.sequence",
        lazy="raise_on_sql",  # async safety: an accidental lazy load errors instead of blocking the loop
    )


class DiagnosticMessage(UUIDMixin, Base):
    __tablename__ = "diagnostic_messages"
    __table_args__ = (
        CheckConstraint("role in ('interviewer','visitor')", name="diagnostic_messages_role_valid"),
        Index("ix_diagnostic_messages_session_sequence", "session_id", "sequence"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    question_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped["DiagnosticSession"] = relationship(back_populates="messages")
