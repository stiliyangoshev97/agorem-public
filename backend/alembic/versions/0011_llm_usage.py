"""security: llm_usage append-only ledger (per-call model spend, hashed IP)

Revision ID: 0011_llm_usage
Revises: 0010_admin
Create Date: 2026-06-03

The auditable counterpart of credit_transactions but for raw model spend: one row per guarded Claude
or embeddings call, written from core/llm_budget. The daily Redis spend counter reconciles against
sum(cost_cents) for the day. IPs are hashed (GDPR-minimal); user_id is ON DELETE SET NULL so erasing a
user keeps the spend stat without the PII link; session_id is a loose correlation id, NOT a foreign key.
The llm_daily_budget_cents + llm_kill_switch app_settings keys were already seeded in 0001_base.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_llm_usage"
down_revision: str | None = "0010_admin"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "llm_usage",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("feature", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("call_site", sa.Text(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ip_hash", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="ok"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status in ('ok','blocked_budget','blocked_killswitch','error')",
            name="llm_usage_status_valid",
        ),
    )
    op.create_index("ix_llm_usage_created", "llm_usage", ["created_at"])
    op.create_index("ix_llm_usage_feature_created", "llm_usage", ["feature", "created_at"])
    op.create_index("ix_llm_usage_user", "llm_usage", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_llm_usage_user", table_name="llm_usage")
    op.drop_index("ix_llm_usage_feature_created", table_name="llm_usage")
    op.drop_index("ix_llm_usage_created", table_name="llm_usage")
    op.drop_table("llm_usage")
