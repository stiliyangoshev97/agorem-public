"""invoices_to_spreadsheet: card copy now leads with the columns-first flow

Revision ID: 0066_invoices_cols_first
Revises: 0065_ka_flat_pricing
Create Date: 2026-06-25

The product changed to a deterministic ledger: the owner names the columns once, then drops documents
that fill exactly those columns. The catalogue card still described the old "drop first, columns discovered"
behaviour, so this rewrites `content.en.what` to lead with naming the columns. title + who are unchanged
(who is still empty from 0060). Product copy lives in migration seeds (no in-dashboard content editor).
downgrade() restores the prior wording.
"""
from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0066_invoices_cols_first"
down_revision: str | Sequence[str] | None = "0065_ka_flat_pricing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SLUG = "invoices-to-spreadsheet"

_TITLE = "Invoices to Spreadsheet"
_NEW_WHAT = (
    "Name the columns you want once, then drop in your invoices or receipts. Each one is read into "
    "exactly those columns, the rows collect in one running spreadsheet you can download or have "
    "emailed, and your columns are remembered so the next batch needs no setup."
)
_OLD_WHAT = (
    "Drop in your invoices or receipts and they are read into a table. You keep the columns you "
    "want, the rows collect in one running spreadsheet you can download or have emailed, and it "
    "remembers your columns so the next batch needs no setup."
)


def _set_what(what: str) -> None:
    content = {"en": {"title": _TITLE, "what": what, "who": ""}}
    op.execute(
        sa.text("UPDATE products SET content = CAST(:c AS jsonb) WHERE slug = :s").bindparams(
            c=json.dumps(content), s=_SLUG
        )
    )


def upgrade() -> None:
    _set_what(_NEW_WHAT)


def downgrade() -> None:
    _set_what(_OLD_WHAT)
