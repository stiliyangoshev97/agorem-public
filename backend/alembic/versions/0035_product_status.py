"""products: add a lifecycle `status` (draft / coming_soon / live) gated by environment

Revision ID: 0035_product_status
Revises: 0034_subscription_ledger
Create Date: 2026-06-16

`is_active` is all-or-nothing (inactive = 404 everywhere), with no way to show a product as "coming soon"
or to keep a half-built product out of production while building it in dev. This adds a `status` enum
orthogonal to `is_active`: draft (invisible in prod, visible+runnable in dev only), coming_soon (visible
but non-runnable in prod), live (runnable). The server default is 'live', so the existing ai-agreements
row stays live and nothing changes for it. The run guard (server-side, on both the generic run path and
AI Agreements' own scan) enforces it; this migration only adds the column. Downgrade drops it.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035_product_status"
down_revision: str | None = "0034_subscription_ledger"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'live'")),
    )
    op.create_check_constraint(
        "products_status_valid", "products", "status in ('draft','coming_soon','live')"
    )


def downgrade() -> None:
    op.drop_constraint("products_status_valid", "products", type_="check")
    op.drop_column("products", "status")
