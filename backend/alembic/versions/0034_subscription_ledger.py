"""credit_transactions: split subscription_grant into the four subscription life events + add interval

Revision ID: 0034_subscription_ledger
Revises: 0033_info_contact
Create Date: 2026-06-16

The activity log collapsed every subscription movement into one `subscription_grant` kind labelled
"Monthly credits" (wrong for annual), and recorded no cancellation or failed renewal at all. This widens
the `kind` CHECK to four explicit life events (started / renewed / canceled / payment_failed), backfills
the single legacy `subscription_grant` rows to `subscription_renewed`, and adds a nullable `interval`
(monthly|annual) so the activity can label the plan correctly. `kind='adjustment'` is unchanged (only its
client-facing label changes, in i18n). The canceled/payment_failed rows carry credits_delta=0, so the
ledger reconcile invariant (SUM(credits_delta) == spendable) is unaffected. Downgrade collapses the four
back to `subscription_grant` and drops `interval`.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034_subscription_ledger"
down_revision: str | None = "0033_info_contact"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KIND_NEW = (
    "kind in ('topup','spend','refund','adjustment','free_pass',"
    "'subscription_started','subscription_renewed','subscription_canceled','subscription_payment_failed')"
)
_KIND_OLD = "kind in ('topup','spend','refund','adjustment','free_pass','subscription_grant')"
_SUBSCRIPTION_KINDS = (
    "'subscription_started','subscription_renewed','subscription_canceled','subscription_payment_failed'"
)


def upgrade() -> None:
    # Widen the kind column: 'subscription_payment_failed' is 27 chars, past the original varchar(24).
    op.alter_column(
        "credit_transactions", "kind",
        existing_type=sa.String(24), type_=sa.String(32), existing_nullable=False,
    )
    # Drop the old CHECK first so the backfill can introduce the new value.
    op.drop_constraint("credit_transactions_kind_valid", "credit_transactions", type_="check")
    op.execute(
        sa.text(
            "UPDATE credit_transactions SET kind = 'subscription_renewed' WHERE kind = 'subscription_grant'"
        )
    )
    op.create_check_constraint("credit_transactions_kind_valid", "credit_transactions", _KIND_NEW)

    # Monthly vs annual marker, set on the four subscription_* rows (matches subscriptions.interval).
    op.add_column("credit_transactions", sa.Column("interval", sa.Text(), nullable=True))
    op.create_check_constraint(
        "credit_transactions_interval_valid",
        "credit_transactions",
        "interval is null or interval in ('monthly','annual')",
    )


def downgrade() -> None:
    op.drop_constraint("credit_transactions_interval_valid", "credit_transactions", type_="check")
    op.drop_column("credit_transactions", "interval")

    op.drop_constraint("credit_transactions_kind_valid", "credit_transactions", type_="check")
    op.execute(
        sa.text(
            f"UPDATE credit_transactions SET kind = 'subscription_grant' WHERE kind in ({_SUBSCRIPTION_KINDS})"
        )
    )
    op.create_check_constraint("credit_transactions_kind_valid", "credit_transactions", _KIND_OLD)
    # Shrink back: after the collapse, the longest kind is 'subscription_grant' (19), so varchar(24) fits.
    op.alter_column(
        "credit_transactions", "kind",
        existing_type=sa.String(32), type_=sa.String(24), existing_nullable=False,
    )
