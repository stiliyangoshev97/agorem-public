"""product_feedback: client feedback + problem reports, and the operator-tunable feedback settings

Revision ID: 0039_product_feedback
Revises: 0038_site_settings
Create Date: 2026-06-16

One combined table for the two client doorways (feedback after real use, an always-available problem
report), read by the operator in /admin. The message is the client's own plain text (sanitised + capped,
never de-dashed). `product_slug` is a stable snapshot so an item stays attributable even if its product
row is deleted (`product_id` then nulls). Also seeds two operator-flippable app_settings rows: the
feedback prompt threshold (default 3) and the per-kind email-notify toggles. See SPEC Feature: Product
Feedback & Problem Reports. Downgrade drops the table and removes the two settings rows.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039_product_feedback"
down_revision: str | None = "0038_site_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_SETTINGS: dict[str, str] = {
    "feedback_prompt_threshold": "3",  # successful uses of a product before the feedback prompt appears
    "feedback_email_notify": '{"feedback": true, "problem": true}',  # per-kind operator email notifications
}


def upgrade() -> None:
    op.create_table(
        "product_feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("product_slug", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("useful", sa.Boolean(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("viewed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind in ('feedback','problem')", name="product_feedback_kind_valid"),
    )
    op.create_index(
        "ix_product_feedback_created", "product_feedback", [sa.text("created_at DESC")]
    )
    op.create_index(
        "ix_product_feedback_unviewed",
        "product_feedback",
        [sa.text("created_at DESC")],
        postgresql_where=sa.text("viewed = false"),
    )
    op.create_index(
        "ix_product_feedback_user_product", "product_feedback", ["user_id", "product_id"]
    )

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

    op.drop_index("ix_product_feedback_user_product", table_name="product_feedback")
    op.drop_index("ix_product_feedback_unviewed", table_name="product_feedback")
    op.drop_index("ix_product_feedback_created", table_name="product_feedback")
    op.drop_table("product_feedback")
