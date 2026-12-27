"""diagnostic: diagnostic_sessions + diagnostic_messages (three-agent shared-memory diagnostic)

Revision ID: 0003_diagnostic
Revises: 0002_auth
Create Date: 2026-06-02
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import CITEXT

revision: str = "0003_diagnostic"
down_revision: str | None = "0002_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "diagnostic_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("email", CITEXT(), nullable=True),
        sa.Column("locale", sa.String(2), nullable=False, server_default="en"),
        sa.Column("status", sa.String(24), nullable=False, server_default="in_progress"),
        sa.Column("shared_memory", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("covered_topics", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("verdict", sa.String(24), nullable=True),
        sa.Column("report_md", sa.Text(), nullable=True),
        sa.Column("contact_channel", sa.String(16), nullable=True),
        sa.Column("contact_phone", sa.String(32), nullable=True),
        sa.Column("wish_box", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status in ('in_progress','awaiting_verification','verified','completed','abandoned')",
            name="diagnostic_sessions_status_valid",
        ),
        sa.CheckConstraint(
            "verdict is null or verdict in ('strong_fit','fit_document_first','needs_checking','probably_not')",
            name="diagnostic_sessions_verdict_valid",
        ),
        sa.CheckConstraint(
            "contact_channel is null or contact_channel in ('email','whatsapp')",
            name="diagnostic_sessions_contact_channel_valid",
        ),
    )
    op.create_index(
        "ix_diagnostic_sessions_status_updated", "diagnostic_sessions", ["status", "updated_at"]
    )

    op.create_table(
        "diagnostic_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("question_key", sa.String(32), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role in ('interviewer','visitor')", name="diagnostic_messages_role_valid"),
    )
    op.create_index(
        "ix_diagnostic_messages_session_sequence", "diagnostic_messages", ["session_id", "sequence"]
    )


def downgrade() -> None:
    op.drop_index("ix_diagnostic_messages_session_sequence", table_name="diagnostic_messages")
    op.drop_table("diagnostic_messages")
    op.drop_index("ix_diagnostic_sessions_status_updated", table_name="diagnostic_sessions")
    op.drop_table("diagnostic_sessions")
