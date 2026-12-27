"""invoices_to_spreadsheet: hold the batch's document bytes for review + a single-step undo snapshot

Revision ID: 0057_invoices_state
Revises: 0056_invoices
Create Date: 2026-06-22

Two columns the build needs that the first cut (0056) did not have:
  * invoice_reads.source_bytes (BYTEA, null) holds the verified, prepared document bytes (a PDF, or a
    downscaled JPEG photo) for the batch's review window, so the charged read and an add-field re-read can
    run from the stored upload (the owner uploads once); nulled on confirm and by the retention sweep. This
    resolves the SPEC "retention" open question in favour of holding the image for the review window only.
  * invoice_stacks.undo_snapshot (JSONB, null) holds the last destructive post-save edit so the owner can
    undo ONE step (a row delete or a cell edit); not version history.

downgrade() drops both columns.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0057_invoices_state"
down_revision: str | None = "0056_invoices"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("invoice_reads", sa.Column("source_bytes", sa.LargeBinary(), nullable=True))
    op.add_column("invoice_stacks", sa.Column("undo_snapshot", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("invoice_stacks", "undo_snapshot")
    op.drop_column("invoice_reads", "source_bytes")
