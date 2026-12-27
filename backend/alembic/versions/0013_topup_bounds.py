"""credits: seed custom-top-up bounds (credit_topup_min_cents, credit_topup_max_cents)

Revision ID: 0013_topup_bounds
Revises: 0012_auth_code_login
Create Date: 2026-06-05

The wallet top-up gains a custom-amount option (a client may enter their own euro amount, not only a preset
pack). Two operator-flippable guardrails bound it: a minimum (default €5 = 500 cents) and a maximum
(default €1000 = 100000 cents). They live in app_settings like the rate and the packs. The credits service
falls back to the same defaults when a key is absent, so the feature works even before this migration runs;
this seeds the keys for fresh and production databases. Idempotent (skips a key that already exists).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013_topup_bounds"
down_revision: str | None = "0012_auth_code_login"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SEEDS = {
    "credit_topup_min_cents": "500",  # €5
    "credit_topup_max_cents": "100000",  # €1000
}


def upgrade() -> None:
    settings = sa.table(
        "app_settings",
        sa.column("key", sa.Text()),
        sa.column("value", postgresql.JSONB(astext_type=sa.Text())),
    )
    for key, raw in _SEEDS.items():
        op.execute(
            settings.insert()
            .from_select(
                ["key", "value"],
                sa.select(
                    sa.literal(key), sa.cast(sa.literal(raw), postgresql.JSONB)
                ).where(~sa.exists().where(settings.c.key == key)),
            )
        )


def downgrade() -> None:
    op.execute("DELETE FROM app_settings WHERE key IN ('credit_topup_min_cents','credit_topup_max_cents')")
