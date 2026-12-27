"""diagnostic_sessions: add a queryable moderation_flag so flagged sessions are findable in /admin

Revision ID: 0036_diagnostic_moderation_flag
Revises: 0035_product_status
Create Date: 2026-06-16

A diagnostic flagged by the moderation pass as illegal was stored as an ordinary completed/probably_not
row with no flag column, so the operator alert's session reference pointed at something /admin could not
surface as flagged. This adds a dedicated `moderation_flag` column (NOT overloaded onto `verdict`, which
stays its own internal read) plus a partial index for the /admin "flagged" filter. Set to 'illegal' on the
flagged finalize path. Downgrade drops the index, the CHECK, and the column.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036_diagnostic_moderation_flag"
down_revision: str | None = "0035_product_status"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("diagnostic_sessions", sa.Column("moderation_flag", sa.Text(), nullable=True))
    op.create_check_constraint(
        "diagnostic_sessions_moderation_flag_valid",
        "diagnostic_sessions",
        "moderation_flag is null or moderation_flag in ('illegal')",
    )
    op.create_index(
        "ix_diagnostic_sessions_flagged",
        "diagnostic_sessions",
        ["moderation_flag"],
        postgresql_where=sa.text("moderation_flag IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_diagnostic_sessions_flagged", table_name="diagnostic_sessions")
    op.drop_constraint(
        "diagnostic_sessions_moderation_flag_valid", "diagnostic_sessions", type_="check"
    )
    op.drop_column("diagnostic_sessions", "moderation_flag")
