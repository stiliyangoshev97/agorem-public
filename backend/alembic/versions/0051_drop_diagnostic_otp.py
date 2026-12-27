"""drop the dead diagnostic-OTP schema (diagnostic_id column, OTP index, narrow the kind check)

Revision ID: 0051_drop_diagnostic_otp
Revises: 0050_drop_feedback_threshold
Create Date: 2026-06-20

The diagnostic no longer issues its own one-time code. Since the 0.70.0 identity-first pivot the
passwordless login code carries identity, and the diagnostic report is unlocked by the cookie-proven
session (verify_diagnostic depends on get_current_user), so the `diagnostic_otp` token kind, its
`auth_tokens.diagnostic_id` column, and the `ix_auth_tokens_otp_lookup` index are all dead. This
migration deletes any leftover diagnostic_otp rows (single-use, ephemeral, attempt-capped), drops the
index and the column, and narrows the `kind` check to ('login') only. The passwordless login code
(kind='login') is untouched. Downgrade restores the column, index, and the wider check so the chain replays.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0051_drop_diagnostic_otp"
down_revision: str | None = "0050_drop_feedback_threshold"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(sa.text("DELETE FROM auth_tokens WHERE kind = 'diagnostic_otp'"))
    op.drop_constraint("auth_tokens_kind_valid", "auth_tokens", type_="check")
    op.drop_index("ix_auth_tokens_otp_lookup", table_name="auth_tokens")
    op.drop_column("auth_tokens", "diagnostic_id")
    op.create_check_constraint("auth_tokens_kind_valid", "auth_tokens", "kind in ('login')")


def downgrade() -> None:
    op.drop_constraint("auth_tokens_kind_valid", "auth_tokens", type_="check")
    op.add_column(
        "auth_tokens",
        sa.Column("diagnostic_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_auth_tokens_otp_lookup",
        "auth_tokens",
        ["email", "kind", "diagnostic_id", "consumed_at", "created_at"],
    )
    op.create_check_constraint(
        "auth_tokens_kind_valid", "auth_tokens", "kind in ('login','diagnostic_otp')"
    )
