"""app_settings: seed the operator-managed footer social links

Revision ID: 0067_site_social
Revises: 0066_invoices_cols_first
Create Date: 2026-06-25

One new operator-editable row in the existing key/value app_settings store:
`site_social = { facebook, x, linkedin }`, each an http(s) URL or null. It drives the footer's social
links, set at runtime from /admin (no .env, no rebuild), replacing the build-time VITE_SOCIAL_* vars.
The values are read into the public GET /api/site/config. No schema change, one row only; seeded
idempotently so a re-run is safe. Downgrade removes the row. (The emergency LLM controls surfaced in the
same release reuse the existing llm_daily_budget_cents + llm_kill_switch rows, so they need no migration.)
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0067_site_social"
down_revision: str | Sequence[str] | None = "0066_invoices_cols_first"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KEY = "site_social"
_DEFAULT = '{"facebook": null, "x": null, "linkedin": null}'


def upgrade() -> None:
    settings = sa.table(
        "app_settings",
        sa.column("key", sa.Text()),
        sa.column("value", postgresql.JSONB(astext_type=sa.Text())),
    )
    op.execute(
        postgresql.insert(settings)
        .values(key=_KEY, value=sa.cast(sa.literal(_DEFAULT), postgresql.JSONB))
        .on_conflict_do_nothing(index_elements=["key"])
    )


def downgrade() -> None:
    op.execute(sa.text("delete from app_settings where key = 'site_social'"))
