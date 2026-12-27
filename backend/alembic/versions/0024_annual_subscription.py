"""annual subscription option: subscriptions.interval + annual price/allowance settings

Revision ID: 0024_annual_subscription
Revises: 0023_rename_understand_and_sign
Create Date: 2026-06-09

Product Document v14 adds an annual plan beside the monthly one: three months free (pay nine months, get
twelve, about 25% off), with the annual allowance a yearly pool rather than a monthly reset. The
`subscriptions` row gains an `interval` ('monthly' | 'annual', default 'monthly' so existing rows are
correct) and two operator-set defaults are seeded: the annual price (9x the monthly, so the saving is
exactly three months) and the annual allowance pool (12x the monthly). The yearly-pool reset needs no code:
an annual subscription's invoice.paid fires once a year, so the existing set-not-add allowance reset
refreshes the whole pool yearly. See SPEC Feature: Plans, Credits & Usage.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024_annual_subscription"
down_revision: str | None = "0023_rename_understand_and_sign"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_SETTINGS: dict[str, str] = {
    "subscription_annual_price_cents": "8991",        # 9 x 999, the monthly default (three months free)
    "subscription_annual_allowance_credits": "12000",  # 12 x 1000, the monthly allowance as a yearly pool
}


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column("interval", sa.Text(), nullable=False, server_default=sa.text("'monthly'")),
    )
    op.create_check_constraint(
        "subscriptions_interval_valid", "subscriptions", "interval in ('monthly','annual')"
    )
    for key, raw in _SETTINGS.items():
        op.execute(
            sa.text(
                "INSERT INTO app_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
                "ON CONFLICT (key) DO NOTHING"
            ).bindparams(k=key, v=raw)
        )


def downgrade() -> None:
    for key in _SETTINGS:
        op.execute(sa.text("DELETE FROM app_settings WHERE key = :k").bindparams(k=key))
    op.drop_constraint("subscriptions_interval_valid", "subscriptions", type_="check")
    op.drop_column("subscriptions", "interval")
