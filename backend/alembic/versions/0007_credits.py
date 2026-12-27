"""credits: wallets + credit_transactions (append-only ledger) + stripe_events (webhook idempotency)

Revision ID: 0007_credits
Revises: 0006_info_corpus
Create Date: 2026-06-03

Abstract integer credits. `wallets.credits_balance` is a fast-read cache that always equals
SUM(credit_transactions.credits_delta). Two webhook idempotency layers: UNIQUE stripe_events.stripe_event_id
and a partial UNIQUE on credit_transactions.stripe_payment_intent_id WHERE kind='topup'.
The credit_eur_rate + credit_packs settings are already seeded in 0001_base (no re-seed here).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_credits"
down_revision: str | None = "0006_info_corpus"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "wallets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("credits_balance", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("credits_balance >= 0", name="wallets_credits_balance_non_negative"),
    )

    op.create_table(
        "credit_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "wallet_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("wallets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("credits_delta", sa.Integer(), nullable=False),
        sa.Column("balance_after_credits", sa.Integer(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=True),
        sa.Column("stripe_payment_intent_id", sa.Text(), nullable=True),
        sa.Column("stripe_event_id", sa.Text(), nullable=True),
        sa.Column("product_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "reverses_transaction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("credit_transactions.id"),
            nullable=True,
        ),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "kind in ('topup','spend','refund','adjustment')", name="credit_transactions_kind_valid"
        ),
        sa.CheckConstraint(
            "balance_after_credits >= 0", name="credit_transactions_balance_after_non_negative"
        ),
        sa.UniqueConstraint("idempotency_key", name="uq_credit_transactions_idempotency_key"),
    )
    op.create_index(
        "ix_credit_transactions_wallet_created", "credit_transactions", ["wallet_id", "created_at"]
    )
    op.create_index(
        "uq_credit_transactions_topup_payment_intent",
        "credit_transactions",
        ["stripe_payment_intent_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'topup'"),
    )

    op.create_table(
        "stripe_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("stripe_event_id", sa.Text(), nullable=False, unique=True),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("stripe_events")
    op.drop_index("uq_credit_transactions_topup_payment_intent", table_name="credit_transactions")
    op.drop_index("ix_credit_transactions_wallet_created", table_name="credit_transactions")
    op.drop_table("credit_transactions")
    op.drop_table("wallets")
