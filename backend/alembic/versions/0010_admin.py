"""admin: users.is_operator + leads/lead_notes overlay (Operator Dashboard)

Revision ID: 0010_admin
Revises: 0009_agreements
Create Date: 2026-06-03

Adds the operator flag (synced from the ADMIN_EMAILS allowlist on each magic-link verify; the allowlist
evaluated per request against the loaded config remains the authority, never this flag) and the thin
operator follow-up overlay over diagnostic sessions: `leads` (1:1, cascade) + append-only `lead_notes`.
Backfills is_operator for any existing account whose email is on the current allowlist (no re-login).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.config import get_settings

revision: str = "0010_admin"
down_revision: str | None = "0009_agreements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_operator", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    # Backfill from the configured allowlist so an existing operator account is operator immediately.
    allowlist = get_settings().admin_email_list
    if allowlist:
        op.execute(
            sa.text("UPDATE users SET is_operator = true WHERE lower(email) = ANY(:emails)").bindparams(
                sa.bindparam("emails", value=allowlist, type_=postgresql.ARRAY(sa.Text()))
            )
        )

    op.create_table(
        "leads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default="new"),
        sa.Column("channel_used", sa.Text(), nullable=True),
        sa.Column("contacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_action", sa.Text(), nullable=True),
        sa.Column("next_action_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status in ('new','reviewed','contacted','won','lost')", name="leads_status_valid"),
        sa.CheckConstraint(
            "channel_used is null or channel_used in ('email','whatsapp','call','other')",
            name="leads_channel_used_valid",
        ),
    )
    op.create_index("ix_leads_status", "leads", ["status"])
    op.create_index("ix_leads_next_action_at", "leads", ["next_action_at"])

    op.create_table(
        "lead_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "lead_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("leads.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_lead_notes_lead_created", "lead_notes", ["lead_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_lead_notes_lead_created", table_name="lead_notes")
    op.drop_table("lead_notes")
    op.drop_index("ix_leads_next_action_at", table_name="leads")
    op.drop_index("ix_leads_status", table_name="leads")
    op.drop_table("leads")
    op.drop_column("users", "is_operator")
