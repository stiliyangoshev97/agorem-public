"""products: products registry + product_runs (per-run lifecycle), seed the content-generator product

Revision ID: 0008_products
Revises: 0007_credits
Create Date: 2026-06-03

Registry-as-data: a Product carries localized content, a pricing model, and an input_schema the
frontend renders. A ProductRun is one credit-charged execution, ownership-scoped, linked to its spend
via credit_transaction_id. Seeds the reference product (content-generator), flat 50 credits.
"""
from __future__ import annotations

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_products"
down_revision: str | None = "0007_credits"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.Text(), nullable=False, unique=True),
        sa.Column("content", postgresql.JSONB(), nullable=False),
        sa.Column("pricing", postgresql.JSONB(), nullable=False),
        sa.Column("input_schema", postgresql.JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "product_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("input", postgresql.JSONB(), nullable=False),
        sa.Column("output", postgresql.JSONB(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("cost_credits", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "credit_transaction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("credit_transactions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status in ('pending','running','succeeded','failed')", name="product_runs_status_valid"
        ),
    )
    op.create_index("ix_product_runs_user_created", "product_runs", ["user_id", "created_at"])
    op.create_index("ix_product_runs_product", "product_runs", ["product_id"])

    # Seed the reference product (content-generator). Copy is dash-free, EN + IT, Agorem voice.
    content = {
        "en": {
            "title": "Content generator",
            "what": "Writes a calm, on-brand post from a short brief.",
            "who": "For founders who want a clear post without the hype.",
        },
        "it": {
            "title": "Generatore di contenuti",
            "what": "Scrive un post sobrio e coerente col brand da un breve riassunto.",
            "who": "Per chi vuole un post chiaro, senza clamore.",
        },
    }
    pricing = {"type": "flat", "credits": 50}
    input_schema = {
        "fields": [
            {"name": "brief", "type": "textarea", "max": 2000, "required": True},
            {"name": "platform", "type": "select", "required": True,
             "options": ["linkedin", "x", "instagram", "blog"]},
        ]
    }

    products = sa.table(
        "products",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("slug", sa.Text()),
        sa.column("content", postgresql.JSONB()),
        sa.column("pricing", postgresql.JSONB()),
        sa.column("input_schema", postgresql.JSONB()),
        sa.column("is_active", sa.Boolean()),
        sa.column("sort_order", sa.Integer()),
    )
    op.execute(
        products.insert().values(
            id=uuid.uuid4(),
            slug="content-generator",
            content=sa.cast(sa.literal(json.dumps(content)), postgresql.JSONB),
            pricing=sa.cast(sa.literal(json.dumps(pricing)), postgresql.JSONB),
            input_schema=sa.cast(sa.literal(json.dumps(input_schema)), postgresql.JSONB),
            is_active=True,
            sort_order=0,
        )
    )


def downgrade() -> None:
    op.drop_index("ix_product_runs_product", table_name="product_runs")
    op.drop_index("ix_product_runs_user_created", table_name="product_runs")
    op.drop_table("product_runs")
    op.drop_table("products")
