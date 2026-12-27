"""invoices_to_spreadsheet: shorten the catalogue card to one scannable line

Revision ID: 0068_invoices_card_short
Revises: 0067_site_social
Create Date: 2026-06-25

The products page is a scan grid: each card should say what the product does in one short line,
with the fuller "columns once, remembered" story living on the product's own page. The Invoices card
was nearly twice as long as the other two and read like a manual, so this rewrites `content.en.what`
to one outcome-first line. title + who are unchanged (who is still empty from 0060). Product copy lives
in migration seeds (no in-dashboard content editor). downgrade() restores the prior wording.
"""
from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0068_invoices_card_short"
down_revision: str | Sequence[str] | None = "0067_site_social"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SLUG = "invoices-to-spreadsheet"

_TITLE = "Invoices to Spreadsheet"
_NEW_WHAT = (
    "Drop in your invoices and receipts. They turn into rows in a spreadsheet you can download, "
    "no typing."
)
_OLD_WHAT = (
    "Name the columns you want once, then drop in your invoices or receipts. Each one is read into "
    "exactly those columns, the rows collect in one running spreadsheet you can download or have "
    "emailed, and your columns are remembered so the next batch needs no setup."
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
