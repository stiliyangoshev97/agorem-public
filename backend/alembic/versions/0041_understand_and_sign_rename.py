"""understand_and_sign_rename: rename the product slug to its real name + give contract_evaluations a real product link

Revision ID: 0041_understand_and_sign_rename
Revises: 0040_orphan_match_cleanup
Create Date: 2026-06-17

Two linked changes, no behavior change.

(1) Business-identity rename. The product is "Understand and Sign" (display title set in 0023) but its slug
    was still the old working name `ai-agreements`. This renames `products.slug` to `understand-and-sign`
    (the slug drives the public URL, the API path, and the activity-ledger label) and backfills the stored
    slug snapshots on `credit_transactions` and `product_feedback` so the history reads consistently.

(2) Product-link coupling fix. `contract_evaluations` (the Scan/Sign result table) had no link to its product
    row, so code identified the product by the literal string. This adopts the canonical pattern already used
    by `product_feedback` (0039): a nullable `product_id` FK (ON DELETE SET NULL) plus a `product_slug` text
    snapshot. Both are backfilled from the renamed product (every existing evaluation is the Scan/Sign product),
    so My-Products + feedback can join by `product_id` instead of a hardcoded slug, and the link survives a
    future rename or a product deletion.

Down reverses: drop the two columns + index, and restore the slug + the snapshot labels to `ai-agreements`.
See SPEC Feature: AI Agreements (Canonical identity) + Feature: My Products.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0041_understand_and_sign_rename"
down_revision: str | None = "0040_orphan_match_cleanup"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD = "ai-agreements"
_NEW = "understand-and-sign"


def upgrade() -> None:
    # (1) rename the product slug + backfill the stored slug snapshots
    op.execute(
        sa.text("UPDATE products SET slug = :new WHERE slug = :old").bindparams(new=_NEW, old=_OLD)
    )
    op.execute(
        sa.text(
            "UPDATE credit_transactions SET product_slug = :new WHERE product_slug = :old"
        ).bindparams(new=_NEW, old=_OLD)
    )
    op.execute(
        sa.text(
            "UPDATE product_feedback SET product_slug = :new WHERE product_slug = :old"
        ).bindparams(new=_NEW, old=_OLD)
    )

    # (2) give contract_evaluations a real product link (the product_feedback 0039 pattern)
    op.add_column(
        "contract_evaluations",
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column("contract_evaluations", sa.Column("product_slug", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_contract_evaluations_product",
        "contract_evaluations",
        "products",
        ["product_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_contract_evaluations_product", "contract_evaluations", ["product_id"]
    )
    # Every existing evaluation belongs to the (now renamed) Scan/Sign product.
    op.execute(
        sa.text(
            "UPDATE contract_evaluations "
            "SET product_id = (SELECT id FROM products WHERE slug = :new), product_slug = :new "
            "WHERE product_id IS NULL"
        ).bindparams(new=_NEW)
    )


def downgrade() -> None:
    op.drop_index("ix_contract_evaluations_product", table_name="contract_evaluations")
    op.drop_constraint(
        "fk_contract_evaluations_product", "contract_evaluations", type_="foreignkey"
    )
    op.drop_column("contract_evaluations", "product_slug")
    op.drop_column("contract_evaluations", "product_id")

    op.execute(
        sa.text(
            "UPDATE product_feedback SET product_slug = :old WHERE product_slug = :new"
        ).bindparams(new=_NEW, old=_OLD)
    )
    op.execute(
        sa.text(
            "UPDATE credit_transactions SET product_slug = :old WHERE product_slug = :new"
        ).bindparams(new=_NEW, old=_OLD)
    )
    op.execute(
        sa.text("UPDATE products SET slug = :old WHERE slug = :new").bindparams(new=_NEW, old=_OLD)
    )
