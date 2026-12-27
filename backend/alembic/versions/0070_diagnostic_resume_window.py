"""diagnostic_resume_window: seed the operator-set resume window (0.136.0)

An unfinished diagnostic is resumable until this many hours of inactivity, after which the stale sweep
purges it. No table or column change: resume reads the already-persisted shared_memory + covered_topics
+ diagnostic_messages, found by user_id.

Revision ID: 0070_diagnostic_resume_window
Revises: 0069_faq_refresh
Create Date: 2026-06-30
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0070_diagnostic_resume_window"
down_revision: str | None = "0069_faq_refresh"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Operator-flippable: how long an in-progress diagnostic stays resumable before it is abandoned.
    settings = sa.table(
        "app_settings",
        sa.column("key", sa.Text()),
        sa.column("value", postgresql.JSONB(astext_type=sa.Text())),
    )
    op.execute(
        settings.insert().values(
            key="diagnostic_resume_window_hours",
            value=sa.cast(sa.literal("72"), postgresql.JSONB),
        )
    )


def downgrade() -> None:
    op.execute(sa.text("delete from app_settings where key = 'diagnostic_resume_window_hours'"))
