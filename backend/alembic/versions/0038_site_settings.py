"""app_settings: seed the operator-managed site announcement + maintenance toggles

Revision ID: 0038_site_settings
Revises: 0037_product_lifecycle
Create Date: 2026-06-16

Two new operator-flippable rows in the existing key/value app_settings store, each
`{ active: bool, message: { en, it } }`. They drive a dismissible announcement bar and an enforced
maintenance mode, toggled at runtime from /admin (no .env, no restart). No schema change, rows only;
seeded idempotently so a re-run is safe. Downgrade removes the two rows.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0038_site_settings"
down_revision: str | None = "0037_product_lifecycle"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DEFAULT = '{"active": false, "message": {"en": null, "it": null}}'
_KEYS = ("site_announcement", "site_maintenance")


def upgrade() -> None:
    settings = sa.table(
        "app_settings",
        sa.column("key", sa.Text()),
        sa.column("value", postgresql.JSONB(astext_type=sa.Text())),
    )
    for key in _KEYS:
        op.execute(
            postgresql.insert(settings)
            .values(key=key, value=sa.cast(sa.literal(_DEFAULT), postgresql.JSONB))
            .on_conflict_do_nothing(index_elements=["key"])
        )


def downgrade() -> None:
    op.execute(sa.text("delete from app_settings where key in ('site_announcement', 'site_maintenance')"))
