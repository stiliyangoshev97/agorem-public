"""invoices_to_spreadsheet: fix the catalogue copy (the /copy voice gate)

Revision ID: 0058_invoices_copy
Revises: 0057_invoices_state
Create Date: 2026-06-22

The 0056 seed of the catalogue `what` text read "a table you keep the columns you want", which is missing
a word and reads as an error. Product copy lives in migration seeds (there is no in-dashboard content
editor), so this corrects it with an UPDATE. Calm, plain, dash-free, no price, on voice. downgrade()
restores the original wording.
"""
from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0058_invoices_copy"
down_revision: str | None = "0057_invoices_state"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SLUG = "invoices-to-spreadsheet"

_NEW_CONTENT = {
    "en": {
        "title": "Invoices to Spreadsheet",
        "what": (
            "Drop in your invoices or receipts and they are read into a table. You keep the columns you "
            "want, the rows collect in one running spreadsheet you can download or have emailed, and it "
            "remembers your columns so the next batch needs no setup."
        ),
        "who": (
            "For anyone who turns invoices or receipts into spreadsheet rows by hand, a bookkeeper, an "
            "admin, or an owner doing the books."
        ),
    }
}

_OLD_CONTENT = {
    "en": {
        "title": "Invoices to Spreadsheet",
        "what": (
            "Drop in your invoices or receipts and it reads them into a table you keep the columns you "
            "want. The rows fall into one running spreadsheet you can download or have emailed, and it "
            "remembers your columns so the next batch needs no setup."
        ),
        "who": (
            "For anyone who turns invoices or receipts into spreadsheet rows by hand, a bookkeeper, an "
            "admin, or an owner doing the books."
        ),
    }
}


def _set_content(content: dict) -> None:
    op.execute(
        sa.text("UPDATE products SET content = CAST(:c AS jsonb) WHERE slug = :s").bindparams(
            c=json.dumps(content), s=_SLUG
        )
    )


def upgrade() -> None:
    _set_content(_NEW_CONTENT)


def downgrade() -> None:
    _set_content(_OLD_CONTENT)
