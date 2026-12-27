"""pricing: content generator 50 -> 20 credits (a daily tool priced for daily use)

Revision ID: 0028_content_gen_price
Revises: 0027_monthly_allowance_bump
Create Date: 2026-06-09

The content generator is a DAILY tool, and a daily tool must be cheap enough to run every day inside the
monthly allowance. At 50 credits a subscriber got only ~24 runs a month (under one a day) and nothing left
for the rest of the catalogue. At 20 credits it is 60 runs a month (~2 a day, half the allowance at one a
day, room for other tools). Occasional, high-stakes tools
(AI Agreements, 80) stay higher. Down restores 50.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028_content_gen_price"
down_revision: str | None = "0027_monthly_allowance_bump"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _set_credits(value: int) -> None:
    op.execute(
        sa.text(
            "UPDATE products SET pricing = jsonb_set(pricing, '{credits}', to_jsonb(:v)) "
            "WHERE slug = 'content-generator'"
        ).bindparams(v=value)
    )


def upgrade() -> None:
    _set_credits(20)


def downgrade() -> None:
    _set_credits(50)
