"""drop contact fields: users + diagnostic_sessions no longer store a contact channel/phone

Revision ID: 0014_drop_contact_fields
Revises: 0013_topup_bounds
Create Date: 2026-06-06

The diagnostic is email only now: it never captures a phone number or a preferred contact channel.
This drops `contact_channel` + `contact_phone` (and their CHECK constraints) from both `users` and
`diagnostic_sessions`. The operator's own follow-up tracking (`leads.channel_used`) is a different
concept and is untouched. The wish box (`diagnostic_sessions.wish_box`) is kept.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_drop_contact_fields"
down_revision: str | None = "0013_topup_bounds"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("users_contact_channel_valid", "users", type_="check")
    op.drop_column("users", "contact_channel")
    op.drop_column("users", "contact_phone")

    op.drop_constraint(
        "diagnostic_sessions_contact_channel_valid", "diagnostic_sessions", type_="check"
    )
    op.drop_column("diagnostic_sessions", "contact_channel")
    op.drop_column("diagnostic_sessions", "contact_phone")


def downgrade() -> None:
    op.add_column("users", sa.Column("contact_channel", sa.String(16), nullable=True))
    op.add_column("users", sa.Column("contact_phone", sa.String(32), nullable=True))
    op.create_check_constraint(
        "users_contact_channel_valid",
        "users",
        "contact_channel is null or contact_channel in ('email','whatsapp')",
    )

    op.add_column(
        "diagnostic_sessions", sa.Column("contact_channel", sa.String(16), nullable=True)
    )
    op.add_column(
        "diagnostic_sessions", sa.Column("contact_phone", sa.String(32), nullable=True)
    )
    op.create_check_constraint(
        "diagnostic_sessions_contact_channel_valid",
        "diagnostic_sessions",
        "contact_channel is null or contact_channel in ('email','whatsapp')",
    )
