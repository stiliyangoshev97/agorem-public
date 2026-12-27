"""base: app_settings table + seed (founding_phase, credit rate/packs, llm budget/kill-switch)

Revision ID: 0001_base
Revises:
Create Date: 2026-06-02
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_base"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "app_settings",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    seeds = {
        "founding_phase": "true",
        "credit_eur_rate": "1",  # integer euro-cents per credit (1 → €5 = 500 credits)
        "credit_packs": (
            '[{"pack_id":"p5","amount_cents":500,"credits":500,"label":"€5"},'
            '{"pack_id":"p10","amount_cents":1000,"credits":1000,"label":"€10"},'
            '{"pack_id":"p20","amount_cents":2000,"credits":2000,"label":"€20"}]'
        ),
        "llm_daily_budget_cents": "5000",
        "llm_kill_switch": "false",
    }
    settings = sa.table(
        "app_settings",
        sa.column("key", sa.Text()),
        sa.column("value", postgresql.JSONB(astext_type=sa.Text())),
    )
    for key, raw in seeds.items():
        op.execute(
            settings.insert().values(key=key, value=sa.cast(sa.literal(raw), postgresql.JSONB))
        )


def downgrade() -> None:
    op.drop_table("app_settings")
