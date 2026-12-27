"""pricing: monthly allowance 1000 -> 1200, annual pool 12000 -> 14400 (keep three months free)

Revision ID: 0027_monthly_allowance_bump
Revises: 0026_ledger_product_slug
Create Date: 2026-06-09

The monthly plan was priced at the same per-credit rate as a raw top-up (EUR 9.99 for 1000 credits, vs
1000 credits for EUR 10.00 at the top-up rate), so subscribing gave no price advantage. Raising the monthly
allowance to 1200 for the same EUR 9.99 makes the plan a clear ~20% better deal than loose credits, and
the worst-case cost stays bounded. The annual pool moves in step from 12000 to 14400 (= 12 x 1200) so the annual stays exactly
three months free (its price, 8991 = 9 x the monthly 999, is unchanged) and never looks stingier than 12
months of monthly.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027_monthly_allowance_bump"
down_revision: str | None = "0026_ledger_product_slug"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# key -> (new value, previous value)
_CHANGES: dict[str, tuple[str, str]] = {
    "subscription_allowance_credits": ("1200", "1000"),
    "subscription_annual_allowance_credits": ("14400", "12000"),
}


def _set(key: str, value: str) -> None:
    op.execute(
        sa.text(
            "UPDATE app_settings SET value = CAST(:v AS jsonb) WHERE key = :k"
        ).bindparams(k=key, v=value)
    )


def upgrade() -> None:
    for key, (new, _old) in _CHANGES.items():
        _set(key, new)


def downgrade() -> None:
    for key, (_new, old) in _CHANGES.items():
        _set(key, old)
