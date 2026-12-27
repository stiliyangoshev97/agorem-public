"""products: remove the content-generator product (retired, the idea is not being built)

Revision ID: 0029_remove_content_generator
Revises: 0028_content_gen_price
Create Date: 2026-06-11

The content generator is retired from the catalogue. This deletes its registry row outright (not a soft
hide) so no dead product lingers. Order matters: clear the RESTRICT dependency first.

  1) DELETE the product's product_runs (FK product_runs.product_id is ON DELETE RESTRICT, so the row
     delete would otherwise be blocked by any run history). Pre-launch this clears zero rows.
  2) DELETE the products row. Its user_product_match cache rows clear automatically (that FK is
     ON DELETE CASCADE). credit_transactions.product_slug is a denormalized Text label, NOT a foreign
     key, so past spend rows keep reading 'content-generator' for honest ledger history. That is intended.

This is a deliberate destructive data migration: the downgrade re-seeds the product at its last-known state
(flat 20 credits, the 0008 content + input_schema, the 0015 facets, sort_order 1 from 0016) with a fresh
uuid, but it cannot resurrect deleted product_runs. Historical migrations 0008/0015/0016/0028 stay untouched;
they keep seeding/repricing the row on a fresh chain and this migration removes it downstream.
"""
from __future__ import annotations

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029_remove_content_generator"
down_revision: str | None = "0028_content_gen_price"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM product_runs "
            "WHERE product_id IN (SELECT id FROM products WHERE slug = 'content-generator')"
        )
    )
    op.execute(sa.text("DELETE FROM products WHERE slug = 'content-generator'"))


def downgrade() -> None:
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
    pricing = {"type": "flat", "credits": 20}
    input_schema = {
        "fields": [
            {"name": "brief", "type": "textarea", "max": 2000, "required": True},
            {"name": "platform", "type": "select", "required": True,
             "options": ["linkedin", "x", "instagram", "blog"]},
        ]
    }
    match_facets = {
        "shapes": ["do_my_work"],
        "capabilities": ["content_creation"],
        "min_volume_band": None,
        "requires_data_readiness": None,
        "requires_connectable_tools": False,
    }
    products = sa.table(
        "products",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("slug", sa.Text()),
        sa.column("content", postgresql.JSONB()),
        sa.column("pricing", postgresql.JSONB()),
        sa.column("input_schema", postgresql.JSONB()),
        sa.column("match_facets", postgresql.JSONB()),
        sa.column("is_active", sa.Boolean()),
        sa.column("sort_order", sa.Integer()),
    )
    op.execute(
        postgresql.insert(products)
        .values(
            id=uuid.uuid4(),
            slug="content-generator",
            content=sa.cast(sa.literal(json.dumps(content)), postgresql.JSONB),
            pricing=sa.cast(sa.literal(json.dumps(pricing)), postgresql.JSONB),
            input_schema=sa.cast(sa.literal(json.dumps(input_schema)), postgresql.JSONB),
            match_facets=sa.cast(sa.literal(json.dumps(match_facets)), postgresql.JSONB),
            is_active=True,
            sort_order=1,
        )
        .on_conflict_do_nothing(index_elements=["slug"])
    )
