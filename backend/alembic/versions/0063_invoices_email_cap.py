"""invoices_to_spreadsheet: an operator-tunable per-owner daily email-send cap

Revision ID: 0063_invoices_emailcap
Revises: 0062_invoices_pages5
Create Date: 2026-06-22

The "email the spreadsheet" send was bounded only by hardcoded slowapi tiers. This makes the daily cap
operator-tunable: idempotently seed app_settings.invoices_email_daily_max (default 10), which the service
enforces per owner per day via a core/counters daily counter, refusing with a calm 429 before any email
is built. The per-minute slowapi backstop stays; the old per-day RATE_LIMIT_INVOICES_EMAIL tier is dropped
in code so this tunable value is the single source of truth for the daily cap.

upgrade() seeds the setting (idempotent); downgrade() deletes it. No schema change.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0063_invoices_emailcap"
down_revision: str | Sequence[str] | None = "0062_invoices_pages5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO app_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
            "ON CONFLICT (key) DO NOTHING"
        ).bindparams(k="invoices_email_daily_max", v="10")
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM app_settings WHERE key = :k").bindparams(k="invoices_email_daily_max"))
