"""matching: products.match_facets + diagnostic_sessions.business_profile + user_product_match cache

Revision ID: 0015_matching
Revises: 0014_drop_contact_fields
Create Date: 2026-06-06

The Matching feature (diagnostic <-> product fit). Adds the operator-authored `match_facets` to
products, the structured `business_profile` derived once at diagnostic completion, and the
`user_product_match` cache the deterministic scorer writes (one row per user+product). Backfills the
seeded content-generator's facets. See SPEC: Feature: Matching.
"""
from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015_matching"
down_revision: str | None = "0014_drop_contact_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column(
            "match_facets",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "diagnostic_sessions",
        sa.Column("business_profile", postgresql.JSONB(), nullable=True),
    )

    op.create_table(
        "user_product_match",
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
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fits", sa.Boolean(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column(
            "reasons", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column(
            "source_session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("diagnostic_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "product_id", name="uq_user_product_match_user_product"),
    )
    op.create_index("ix_user_product_match_user", "user_product_match", ["user_id"])

    # Backfill the seeded content-generator's facets (shape do_my_work / capability content_creation).
    facets = {
        "shapes": ["do_my_work"],
        "capabilities": ["content_creation"],
        "min_volume_band": None,
        "requires_data_readiness": None,
        "requires_connectable_tools": False,
    }
    products = sa.table(
        "products",
        sa.column("slug", sa.Text()),
        sa.column("match_facets", postgresql.JSONB()),
    )
    op.execute(
        products.update()
        .where(products.c.slug == "content-generator")
        .values(match_facets=sa.cast(sa.literal(json.dumps(facets)), postgresql.JSONB))
    )


def downgrade() -> None:
    op.drop_index("ix_user_product_match_user", table_name="user_product_match")
    op.drop_table("user_product_match")
    op.drop_column("diagnostic_sessions", "business_profile")
    op.drop_column("products", "match_facets")
