"""invoices_to_spreadsheet: lower the PDF page cap from 15 to 5 (the size of a real invoice)

Revision ID: 0062_invoices_pages5
Revises: 0061_invoices_emailpage
Create Date: 2026-06-22

A measurement with real Haiku 4.5 vision (2026-06-22) showed that a typical invoice, receipt, or
photo reads well at 3 credits, but a long, dense multi-page statement failed the read (it produced
more rows than the 6000-token output budget can return, so the JSON truncated and the read came back
empty). The product's job is invoices and receipts (short documents), so the page cap is lowered to 5: an accepted PDF is now invoice-sized,
always reads within the output budget; a longer PDF is refused PRE-CHARGE (the
existing too_many_pages doorman in validate_batch), never read-then-failed-then-charged. The price is
unchanged (flat 3 credits); per-page / variable pricing was considered and rejected.

This is a pure app_settings value change. upgrade() sets invoices_pdf_max_pages = 5; downgrade()
restores 15.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0062_invoices_pages5"
down_revision: str | Sequence[str] | None = "0061_invoices_emailpage"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE app_settings SET value = CAST(:v AS jsonb) WHERE key = :k"
        ).bindparams(k="invoices_pdf_max_pages", v="5")
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE app_settings SET value = CAST(:v AS jsonb) WHERE key = :k"
        ).bindparams(k="invoices_pdf_max_pages", v="15")
    )
