"""activity labels: credit_transactions.product_slug + backfill existing spends

Revision ID: 0026_ledger_product_slug
Revises: 0025_info_annual_pricing
Create Date: 2026-06-09

The account activity log named every spend a bare "Used". This adds `product_slug` to the ledger so each
spend records the product it paid for, shown localized in the account. New spends set it at charge time;
this migration backfills the existing rows so the history reads correctly too: generic product spends from
their `product_run_id` (join product_runs -> products.slug), and the AI Agreements (Understand and Sign)
spends from the back-reference `contract_evaluations.credit_transaction_id` to the literal slug
'ai-agreements' (that flow charges with no product_run_id). See SPEC Feature: Plans, Credits & Usage.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026_ledger_product_slug"
down_revision: str | None = "0025_info_annual_pricing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("credit_transactions", sa.Column("product_slug", sa.Text(), nullable=True))

    # Backfill generic product spends from their run -> product slug.
    op.execute(
        sa.text(
            """
            UPDATE credit_transactions ct
            SET product_slug = p.slug
            FROM product_runs r
            JOIN products p ON p.id = r.product_id
            WHERE ct.kind = 'spend'
              AND ct.product_run_id IS NOT NULL
              AND r.id = ct.product_run_id
              AND ct.product_slug IS NULL
            """
        )
    )

    # Backfill AI Agreements spends (no product_run_id) via the evaluation back-reference.
    op.execute(
        sa.text(
            """
            UPDATE credit_transactions ct
            SET product_slug = 'ai-agreements'
            FROM contract_evaluations ce
            WHERE ct.kind = 'spend'
              AND ce.credit_transaction_id = ct.id
              AND ct.product_slug IS NULL
            """
        )
    )


def downgrade() -> None:
    op.drop_column("credit_transactions", "product_slug")
