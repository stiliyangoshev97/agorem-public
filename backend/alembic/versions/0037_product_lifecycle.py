"""products: operator-managed lifecycle (add beta + maintenance; beta_emails + lifecycle_messages)

Revision ID: 0037_product_lifecycle
Revises: 0036_diagnostic_moderation_flag
Create Date: 2026-06-16

0035 added a `status` (draft / coming_soon / live) gated by environment. This evolves it into a fully
operator-managed lifecycle controlled at runtime from /admin: it widens the CHECK to add `beta`
(runnable only by an operator-set tester allowlist) and `maintenance` (visible, non-runnable, with an
operator-written client-visible reason), and adds two operator-managed columns:

  beta_emails        jsonb '[]'  — lowercased tester emails; only consulted when status='beta'
  lifecycle_messages jsonb '{}'  — { coming_soon:{en,it}, maintenance:{en,it} }, each side optional

The control axis is now identity (operator / beta tester / everyone), not the environment. Existing rows
keep status='live' with an empty allowlist and no custom messages, so nothing changes for them. The run
guard (server-side, on both the generic run path and AI Agreements' own scan) enforces it; this migration
only widens the CHECK and adds the columns. Downgrade collapses beta->coming_soon and maintenance->live,
restores the 0035 CHECK, and drops the two columns.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0037_product_lifecycle"
down_revision: str | None = "0036_diagnostic_moderation_flag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("products_status_valid", "products", type_="check")
    op.create_check_constraint(
        "products_status_valid",
        "products",
        "status in ('draft','coming_soon','beta','live','maintenance')",
    )
    op.add_column(
        "products",
        sa.Column(
            "beta_emails",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "products",
        sa.Column(
            "lifecycle_messages",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    # Collapse the two new states onto values the 0035 CHECK allows, so the narrower CHECK can be restored.
    op.execute("update products set status = 'coming_soon' where status = 'beta'")
    op.execute("update products set status = 'live' where status = 'maintenance'")
    op.drop_constraint("products_status_valid", "products", type_="check")
    op.create_check_constraint(
        "products_status_valid", "products", "status in ('draft','coming_soon','live')"
    )
    op.drop_column("products", "lifecycle_messages")
    op.drop_column("products", "beta_emails")
