"""admin leads simplified: drop the sales-CRM overlay, keep contacted + a single editable note

Revision ID: 0031_simplify_leads
Revises: 0030_user_is_active
Create Date: 2026-06-14

The operator Leads panel is reduced to what the founder uses: a client list (grouped by email) where each
finished diagnostic carries just a `contacted` boolean and one editable `notes` box. The sales pipeline
(`status`), the contact `channel_used` + `contacted_at`, the `next_action(_at)` follow-up, and the
`last_reviewed_at` stamp are dropped; the append-only `lead_notes` table is folded into `leads.notes`
(each lead's notes concatenated oldest-first) and dropped. The diagnostic's `verdict` is untouched (it
stays on diagnostic_sessions, consumed by matching + the client report; only its admin surface is removed).
Down re-creates the old shape best-effort; it cannot re-split the folded notes back into separate rows.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0031_simplify_leads"
down_revision: str | None = "0030_user_is_active"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # New shape: a simple contacted flag + one editable note per diagnostic.
    op.add_column(
        "leads",
        sa.Column("contacted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("leads", sa.Column("notes", sa.Text(), nullable=True))

    # Fold the append-only lead_notes into the single editable note box before dropping the table.
    op.execute(
        sa.text(
            """
            UPDATE leads
            SET notes = sub.body
            FROM (
                SELECT lead_id, string_agg(body, :sep ORDER BY created_at) AS body
                FROM lead_notes
                GROUP BY lead_id
            ) AS sub
            WHERE leads.id = sub.lead_id
            """
        ).bindparams(sep="\n\n")
    )

    op.drop_index("ix_lead_notes_lead_created", table_name="lead_notes")
    op.drop_table("lead_notes")

    # Drop the sales-CRM overlay (indexes + checks before the columns they cover).
    op.drop_index("ix_leads_next_action_at", table_name="leads")
    op.drop_index("ix_leads_status", table_name="leads")
    op.drop_constraint("leads_status_valid", "leads", type_="check")
    op.drop_constraint("leads_channel_used_valid", "leads", type_="check")
    op.drop_column("leads", "last_reviewed_at")
    op.drop_column("leads", "next_action_at")
    op.drop_column("leads", "next_action")
    op.drop_column("leads", "contacted_at")
    op.drop_column("leads", "channel_used")
    op.drop_column("leads", "status")


def downgrade() -> None:
    # Best-effort reverse. NOTE: the folded notes cannot be re-split into separate lead_notes rows,
    # so this restores the old columns/table empty (no data migration back).
    op.add_column("leads", sa.Column("status", sa.Text(), nullable=False, server_default="new"))
    op.add_column("leads", sa.Column("channel_used", sa.Text(), nullable=True))
    op.add_column("leads", sa.Column("contacted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("leads", sa.Column("next_action", sa.Text(), nullable=True))
    op.add_column("leads", sa.Column("next_action_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("leads", sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "leads_status_valid", "leads", "status in ('new','reviewed','contacted','won','lost')"
    )
    op.create_check_constraint(
        "leads_channel_used_valid",
        "leads",
        "channel_used is null or channel_used in ('email','whatsapp','call','other')",
    )
    op.create_index("ix_leads_status", "leads", ["status"])
    op.create_index("ix_leads_next_action_at", "leads", ["next_action_at"])

    op.create_table(
        "lead_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "lead_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("leads.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_lead_notes_lead_created", "lead_notes", ["lead_id", "created_at"])

    op.drop_column("leads", "notes")
    op.drop_column("leads", "contacted")
