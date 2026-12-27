"""auth: code login replaces magic link (auth_tokens kind login|diagnostic_otp, users.name nullable)

Revision ID: 0012_auth_code_login
Revises: 0011_llm_usage
Create Date: 2026-06-03

Account login moves from a clicked magic link to an emailed 6-digit code (same family as the diagnostic
OTP). The `auth_tokens.kind` CHECK becomes ('login','diagnostic_otp'); any stale 'magic_link' rows are
deleted first (they are ephemeral, single-use, short-TTL proofs, so dropping them logs no one out who is
mid-flow). `users.name` becomes nullable: a diagnostic-created account has no name until the visitor sets
one, while a login-created account is asked for a name right after the code.
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0012_auth_code_login"
down_revision: str | None = "0011_llm_usage"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Drop any ephemeral magic-link tokens before the CHECK forbids the value.
    op.execute("DELETE FROM auth_tokens WHERE kind = 'magic_link'")
    op.drop_constraint("auth_tokens_kind_valid", "auth_tokens", type_="check")
    op.create_check_constraint(
        "auth_tokens_kind_valid", "auth_tokens", "kind in ('login','diagnostic_otp')"
    )
    op.alter_column("users", "name", nullable=True)


def downgrade() -> None:
    # Backfill a placeholder so the NOT NULL can be restored (no original names survive a downgrade).
    op.execute("UPDATE users SET name = '' WHERE name IS NULL")
    op.alter_column("users", "name", nullable=False)
    op.drop_constraint("auth_tokens_kind_valid", "auth_tokens", type_="check")
    op.create_check_constraint(
        "auth_tokens_kind_valid", "auth_tokens", "kind in ('magic_link','diagnostic_otp')"
    )
