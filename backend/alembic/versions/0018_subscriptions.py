"""hybrid payment: subscription + monthly allowance + free taste

Revision ID: 0018_subscriptions
Revises: 0017_upload_hardening
Create Date: 2026-06-07

Moves pricing from credits-only to the hybrid model (Product Doc v13 + Website Spec v10). The wallet
grows a second bucket: `allowance_credits` (the subscription's monthly grant, resets each period) beside
`credits_balance` (purchased + the free taste, persists). Spend draws allowance-first. Adds the
`subscriptions` table (Stripe recurring), a `bucket` column + two new ledger kinds on
`credit_transactions`, and seeds the operator-set plan settings. See SPEC Feature: Plans, Credits & Usage.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018_subscriptions"
down_revision: str | None = "0017_upload_hardening"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_SETTINGS: dict[str, str] = {
    "subscription_price_cents": "999",          # the €9.99 recurring plan
    "subscription_allowance_credits": "1000",   # monthly allowance the plan grants (resets each period)
    "free_pass_credits": "80",                  # one-time free taste on registration
}


def upgrade() -> None:
    # ── wallets: the resetting allowance bucket + the one-time free-taste guard ──
    op.add_column(
        "wallets",
        sa.Column("allowance_credits", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column("wallets", sa.Column("allowance_period_end", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "wallets",
        sa.Column("free_pass_granted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_check_constraint(
        "wallets_allowance_credits_non_negative", "wallets", "allowance_credits >= 0"
    )

    # ── credit_transactions: which bucket a row moved + two new (longer) kinds ──
    op.add_column(
        "credit_transactions",
        sa.Column("bucket", sa.Text(), nullable=False, server_default="purchased"),
    )
    op.create_check_constraint(
        "credit_transactions_bucket_valid", "credit_transactions", "bucket in ('purchased','allowance')"
    )
    # 'subscription_grant' is 18 chars; the original column was varchar(16).
    op.alter_column(
        "credit_transactions", "kind", existing_type=sa.String(16), type_=sa.String(24), nullable=False
    )
    op.drop_constraint("credit_transactions_kind_valid", "credit_transactions", type_="check")
    op.create_check_constraint(
        "credit_transactions_kind_valid",
        "credit_transactions",
        "kind in ('topup','spend','refund','adjustment','free_pass','subscription_grant')",
    )

    # ── subscriptions (Stripe recurring; one per user) ──
    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            unique=True,
            nullable=False,
        ),
        sa.Column("stripe_customer_id", sa.Text(), nullable=True),
        sa.Column("stripe_subscription_id", sa.Text(), unique=True, nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("plan_credits", sa.Integer(), nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status in ('active','past_due','canceled','incomplete')", name="subscriptions_status_valid"
        ),
    )

    # ── idempotent app_settings seed (operator-set defaults) ──
    for key, raw in _SETTINGS.items():
        op.execute(
            sa.text(
                "INSERT INTO app_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
                "ON CONFLICT (key) DO NOTHING"
            ).bindparams(k=key, v=raw)
        )


def downgrade() -> None:
    for key in _SETTINGS:
        op.execute(sa.text("DELETE FROM app_settings WHERE key = :k").bindparams(k=key))

    op.drop_table("subscriptions")

    op.drop_constraint("credit_transactions_kind_valid", "credit_transactions", type_="check")
    op.create_check_constraint(
        "credit_transactions_kind_valid",
        "credit_transactions",
        "kind in ('topup','spend','refund','adjustment')",
    )
    op.alter_column(
        "credit_transactions", "kind", existing_type=sa.String(24), type_=sa.String(16), nullable=False
    )
    op.drop_constraint("credit_transactions_bucket_valid", "credit_transactions", type_="check")
    op.drop_column("credit_transactions", "bucket")

    op.drop_constraint("wallets_allowance_credits_non_negative", "wallets", type_="check")
    op.drop_column("wallets", "free_pass_granted")
    op.drop_column("wallets", "allowance_period_end")
    op.drop_column("wallets", "allowance_credits")
