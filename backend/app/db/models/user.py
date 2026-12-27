"""User — a passwordless account, identified by a verified (case-insensitive) email.

Holds what the product needs: name, last-login, the recorded GDPR/terms consent, an optional marketing
opt-in, and the moderation/erasure flags. No password column, ever. Wallet + signed agreements live in
their own features.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, Text, text
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class User(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "users"

    # Nullable: a diagnostic-created account has no name until the visitor sets one (the diagnostic
    # never asks for a name); a login-created account is asked for a name right after the code.
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    email: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Synced on each login verify from the ADMIN_EMAILS allowlist; the allowlist (evaluated per
    # request by get_current_operator against the loaded config) remains the authority, never this flag.
    is_operator: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    # Operator-controlled account moderation: an abused account is deactivated (blocked from every
    # authenticated request, re-read per request in get_current_user) and its subscription cancelled.
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deactivated_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Recorded GDPR consent: accepting the Terms (which carry the lawful-use + 18+/authority affirmation)
    # and the Privacy Policy, captured at account creation (the register name step or the diagnostic verify)
    # and backfilled via the profile-completion modal for older accounts. terms_version is what was agreed to.
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    terms_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Marketing email is opt-in (default off), separate from the terms acceptance; honoured by the future
    # marketing tab + a one-click unsubscribe. marketing_opt_in_at stamps the most recent opt-in.
    marketing_opt_in: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    marketing_opt_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Right to erasure: set when the user deletes their own account. The row is anonymised in place (email
    # tombstoned, name cleared, is_active false); financial + signed-agreement records are retained, de-identified.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
