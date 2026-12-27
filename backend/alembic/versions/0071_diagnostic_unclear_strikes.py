"""diagnostic_unclear_strikes: gibberish strike counter + operator-set limit (0.137.0)

An unintelligible answer holds the visitor on the same question and increments unclear_strikes; reaching
diagnostic_unclear_strike_limit (default 3) forces the run complete, so the existing 14-day cooldown blocks
a retry. A clear answer resets the counter.

Revision ID: 0071_diagnostic_unclear_strikes
Revises: 0070_diagnostic_resume_window
Create Date: 2026-06-30
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0071_diagnostic_unclear_strikes"
down_revision: str | None = "0070_diagnostic_resume_window"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "diagnostic_sessions",
        sa.Column("unclear_strikes", sa.Integer(), nullable=False, server_default="0"),
    )
    # Operator-tunable: how many unintelligible answers in a row end the run (then the 14-day cooldown).
    settings = sa.table(
        "app_settings",
        sa.column("key", sa.Text()),
        sa.column("value", postgresql.JSONB(astext_type=sa.Text())),
    )
    op.execute(
        settings.insert().values(
            key="diagnostic_unclear_strike_limit",
            value=sa.cast(sa.literal("3"), postgresql.JSONB),
        )
    )


def downgrade() -> None:
    op.execute(sa.text("delete from app_settings where key = 'diagnostic_unclear_strike_limit'"))
    op.drop_column("diagnostic_sessions", "unclear_strikes")
