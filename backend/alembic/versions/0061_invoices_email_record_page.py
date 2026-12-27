"""invoices_to_spreadsheet: a "last sent" email record on the stack + the running-sheet page size

Revision ID: 0061_invoices_emailpage
Revises: 0060_invoices_who
Create Date: 2026-06-22

Two small additions, no behaviour removed:
  * invoice_stacks.last_emailed_at (timestamptz, null) + last_emailed_to (jsonb, null) record the LAST email
    send of the sheet (when + to whom), surfaced as a calm "last sent to X on Y" line. The last send only,
    not a growing log (overwritten each send); null until the first send.
  * app_settings.invoices_rows_page (default 100) is the running-sheet page size, so the sheet loads its rows
    a page at a time ("load more") instead of rendering thousands at once. Idempotent seed.

downgrade() drops the two columns and the seeded setting.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0061_invoices_emailpage"
down_revision: str | Sequence[str] | None = "0060_invoices_who"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("invoice_stacks", sa.Column("last_emailed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("invoice_stacks", sa.Column("last_emailed_to", postgresql.JSONB(), nullable=True))
    op.execute(
        sa.text(
            "INSERT INTO app_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
            "ON CONFLICT (key) DO NOTHING"
        ).bindparams(k="invoices_rows_page", v="100")
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM app_settings WHERE key = :k").bindparams(k="invoices_rows_page"))
    op.drop_column("invoice_stacks", "last_emailed_to")
    op.drop_column("invoice_stacks", "last_emailed_at")
