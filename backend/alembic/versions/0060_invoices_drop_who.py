"""invoices_to_spreadsheet: drop the catalogue 'who' line (not needed on the card)

Revision ID: 0060_invoices_who
Revises: 0059_invoices_multirow
Create Date: 2026-06-22

The product card and detail render `content.en.who` only when it is non-empty. The operator decided the
"For anyone who turns invoices or receipts..." line is not needed, so this empties `who` (the card/detail
then omit it). Product copy lives in migration seeds (no in-dashboard content editor). title + what are
unchanged. downgrade() restores the prior wording.
"""
from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060_invoices_who"
down_revision: str | Sequence[str] | None = "0059_invoices_multirow"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SLUG = "invoices-to-spreadsheet"

_TITLE = "Invoices to Spreadsheet"
_WHAT = (
    "Drop in your invoices or receipts and they are read into a table. You keep the columns you "
    "want, the rows collect in one running spreadsheet you can download or have emailed, and it "
    "remembers your columns so the next batch needs no setup."
)
_OLD_WHO = (
    "For anyone who turns invoices or receipts into spreadsheet rows by hand, a bookkeeper, an "
    "admin, or an owner doing the books."
)


def _set_content(who: str) -> None:
    content = {"en": {"title": _TITLE, "what": _WHAT, "who": who}}
    op.execute(
        sa.text("UPDATE products SET content = CAST(:c AS jsonb) WHERE slug = :s").bindparams(
            c=json.dumps(content), s=_SLUG
        )
    )


def upgrade() -> None:
    _set_content("")


def downgrade() -> None:
    _set_content(_OLD_WHO)
