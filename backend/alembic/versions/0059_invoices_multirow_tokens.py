"""invoices_to_spreadsheet: raise the extraction output cap for multi-row (statement) reads

Revision ID: 0059_invoices_multirow
Revises: 0058_invoices_copy
Create Date: 2026-06-22

A document that is itself a table of repeated entries (a bank/card/exchange statement, an itemised invoice)
is now read into one row per line. The broad pass emits a token-efficient columnar JSON (labels once, then a
value array per row), but a long statement still needs far more output budget than a single invoice. The
0056 seed of `invoices_extract_max_tokens` (1200) truncated a real multi-page statement, failing the read.
This raises it to 6000 (fits roughly 60 to 70 columnar rows). The per-document price stays one charge
regardless of rows. downgrade() restores 1200.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0059_invoices_multirow"
down_revision: str | Sequence[str] | None = "0058_invoices_copy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KEY = "invoices_extract_max_tokens"
_NEW = "6000"
_OLD = "1200"


def _set(value: str) -> None:
    op.execute(
        sa.text("UPDATE app_settings SET value = CAST(:v AS jsonb) WHERE key = :k").bindparams(
            v=value, k=_KEY
        )
    )


def upgrade() -> None:
    _set(_NEW)


def downgrade() -> None:
    _set(_OLD)
