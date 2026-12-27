"""users: add is_active (+ deactivation audit) so an operator can deactivate/reactivate an account

Revision ID: 0030_user_is_active
Revises: 0029_remove_content_generator
Create Date: 2026-06-11

An operator can deactivate an account abused for illegal activity (and reactivate it). `is_active` is the
single enforcement flag, re-read on every request in get_current_user, so a deactivated user's still-valid
session cookie is rejected immediately (the cookie is signature-only; this flag is the authority, the same
pattern as the operator allowlist). `deactivated_at` + `deactivated_reason` are the audit trail (the
trigger is abuse, so the reason is recorded). Existing rows backfill to active via the server default.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030_user_is_active"
down_revision: str | None = "0029_remove_content_generator"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column("users", sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("deactivated_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "deactivated_reason")
    op.drop_column("users", "deactivated_at")
    op.drop_column("users", "is_active")
