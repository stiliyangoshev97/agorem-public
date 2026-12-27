"""diagnostic_reuse: business_fingerprint + same-email index + cooldown/retention settings (Feature 4.1)

Revision ID: 0004_diagnostic_reuse
Revises: 0003_diagnostic
Create Date: 2026-06-02
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_diagnostic_reuse"
down_revision: str | None = "0003_diagnostic"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "diagnostic_sessions",
        sa.Column("business_fingerprint", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_diagnostic_sessions_email_status_completed",
        "diagnostic_sessions",
        ["email", "status", "completed_at"],
    )

    # Operator-flippable defaults read by the diagnostic re-use policy (admin tunes them in Slice B).
    settings = sa.table(
        "app_settings",
        sa.column("key", sa.Text()),
        sa.column("value", postgresql.JSONB(astext_type=sa.Text())),
    )
    for key, raw in (("diagnostic_rerun_cooldown_days", "14"), ("diagnostic_verified_retention_months", "24")):
        op.execute(settings.insert().values(key=key, value=sa.cast(sa.literal(raw), postgresql.JSONB)))


def downgrade() -> None:
    op.execute(
        sa.text(
            "delete from app_settings where key in "
            "('diagnostic_rerun_cooldown_days','diagnostic_verified_retention_months')"
        )
    )
    op.drop_index("ix_diagnostic_sessions_email_status_completed", table_name="diagnostic_sessions")
    op.drop_column("diagnostic_sessions", "business_fingerprint")
