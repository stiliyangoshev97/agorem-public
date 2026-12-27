"""AuthToken — a single-use, time-limited proof-of-email secret (the passwordless account-login code).

Only the bcrypt hash of the secret is stored; the code is a 6-digit numeric. Consumed once, attempt-capped.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin

LOGIN = "login"


class AuthToken(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "auth_tokens"
    __table_args__ = (
        CheckConstraint("kind in ('login')", name="auth_tokens_kind_valid"),
        CheckConstraint("attempts >= 0", name="auth_tokens_attempts_nonneg"),
        Index("ix_auth_tokens_email_kind_consumed", "email", "kind", "consumed_at"),
        Index("ix_auth_tokens_expires_at", "expires_at"),
    )

    email: Mapped[str] = mapped_column(CITEXT, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    # name is collected at verify (for a new account), not here, so the email step never reveals whether
    # the address is registered.
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
