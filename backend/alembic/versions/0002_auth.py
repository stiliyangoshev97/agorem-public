"""auth: users + auth_tokens (passwordless magic-link + diagnostic OTP)

Revision ID: 0002_auth
Revises: 0001_base
Create Date: 2026-06-02
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import CITEXT

revision: str = "0002_auth"
down_revision: str | None = "0001_base"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS "citext"')

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("email", CITEXT(), nullable=False),
        sa.Column("locale", sa.String(2), nullable=False, server_default="en"),
        sa.Column("contact_channel", sa.String(16), nullable=True),
        sa.Column("contact_phone", sa.String(32), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint(
            "contact_channel is null or contact_channel in ('email','whatsapp')",
            name="users_contact_channel_valid",
        ),
    )

    op.create_table(
        "auth_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", CITEXT(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("secret_hash", sa.String(128), nullable=False),
        sa.Column("diagnostic_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(120), nullable=True),
        sa.Column("locale", sa.String(2), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind in ('magic_link','diagnostic_otp')", name="auth_tokens_kind_valid"),
        sa.CheckConstraint("attempts >= 0", name="auth_tokens_attempts_nonneg"),
    )
    op.create_index("ix_auth_tokens_email_kind_consumed", "auth_tokens", ["email", "kind", "consumed_at"])
    op.create_index(
        "ix_auth_tokens_otp_lookup", "auth_tokens", ["email", "kind", "diagnostic_id", "consumed_at", "created_at"]
    )
    op.create_index("ix_auth_tokens_expires_at", "auth_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_auth_tokens_expires_at", table_name="auth_tokens")
    op.drop_index("ix_auth_tokens_otp_lookup", table_name="auth_tokens")
    op.drop_index("ix_auth_tokens_email_kind_consumed", table_name="auth_tokens")
    op.drop_table("auth_tokens")
    op.drop_table("users")
