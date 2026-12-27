"""agreements: record the recipients of the one-time executed-copy send

Revision ID: 0064_agreement_sentto
Revises: 0063_invoices_emailcap
Create Date: 2026-06-22

Understand and Sign recorded only sent_at when a signed contract was emailed, so the documents history
could show "Sent" but never who it went to. Add agreements.sent_to (jsonb, null) to store the recipient
list of the one-time send, surfaced in the documents list as "Sent to X on <date>". It is an owner-only
delivery record, separate from the immutable eIDAS signature evidence.

upgrade() adds the column; downgrade() drops it. No data backfill, no settings.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0064_agreement_sentto"
down_revision: str | Sequence[str] | None = "0063_invoices_emailcap"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("agreements", sa.Column("sent_to", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("agreements", "sent_to")
