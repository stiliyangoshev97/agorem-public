"""orphan_match_cleanup: clear product matches no completed diagnostic backs

Revision ID: 0040_orphan_match_cleanup
Revises: 0039_product_feedback
Create Date: 2026-06-17

No schema change, data only. Enforces the Matching invariant on release: a "fits you" product is shown
only while a live `completed` diagnostic backs it. Earlier, the retention/stale sweep purged diagnostic
sessions without reconciling the match cache (the FK only `SET NULL`s `source_session_id`), so a user
whose backing diagnostics were removed could keep orphaned `user_product_match` rows. This deletes every
match row whose owner has no `completed` diagnostic left. Idempotent (re-running is a no-op once clean).
The write-path reconcile (now on every deletion path, including the sweep) plus the read-path backstop
keep it from recurring. Downgrade is a no-op: deleted orphans cannot be resurrected, and they were
already invalid. See SPEC Feature: Matching -> Erasure/retention.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040_orphan_match_cleanup"
down_revision: str | None = "0039_product_feedback"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # NOT EXISTS, not NOT IN: legacy anonymous diagnostics have a NULL user_id, and `NOT IN` against a
    # subquery containing a NULL evaluates to NULL for every row, so it would delete nothing. NOT EXISTS
    # is NULL-safe and correctly clears matches whose owner has no `completed` diagnostic.
    op.execute(
        sa.text(
            "DELETE FROM user_product_match m "
            "WHERE NOT EXISTS ("
            "  SELECT 1 FROM diagnostic_sessions d "
            "  WHERE d.user_id = m.user_id AND d.status = 'completed'"
            ")"
        )
    )


def downgrade() -> None:
    # No-op: the deleted rows were orphaned matches (no completed diagnostic backing them) and cannot,
    # and should not, be resurrected.
    pass
