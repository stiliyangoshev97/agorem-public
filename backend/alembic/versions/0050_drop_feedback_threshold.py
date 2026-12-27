"""drop the inert feedback_prompt_threshold app_settings row

Revision ID: 0050_drop_feedback_threshold
Revises: 0049_us_price_50
Create Date: 2026-06-20

The automatic after-N-uses feedback prompt was removed (2026-06-20): feedback is now a manual link the
client opens himself on each product page. Its operator-tunable threshold (`feedback_prompt_threshold`,
seeded by 0039) is no longer read by any code, so this migration deletes that single app_settings row.
The per-kind `feedback_email_notify` row stays (the email toggles are unchanged). Data-only: no table or
column change. Downgrade re-seeds the row so the chain replays cleanly.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050_drop_feedback_threshold"
down_revision: str | None = "0049_us_price_50"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_KEY = "feedback_prompt_threshold"


def upgrade() -> None:
    op.execute(sa.text("DELETE FROM app_settings WHERE key = :k").bindparams(k=_KEY))


def downgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO app_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
            "ON CONFLICT (key) DO NOTHING"
        ).bindparams(k=_KEY, v="3")
    )
