"""@fileoverview Diagnostic as a pure product matcher: products.match_tags replaces the matching vocabulary.

The diagnostic stops producing a four-verdict read and the controlled-vocabulary profile/scorer. Each
product now carries `match_tags` (1 to 3 plain-language work descriptors) that one grounded matcher reads
the business picture against. This migration: adds `products.match_tags` and backfills the two live
products; drops `products.match_facets`; drops `diagnostic_sessions.verdict` (+ its CHECK) and
`diagnostic_sessions.business_profile`; drops `user_product_match.score` + `reasons` (presence of a row now
means "fits"; the `fits` column is kept and always written true). See SPEC: Feature: Matching / The Diagnostic.
(Revision id kept short: version_num is varchar(32).)
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0048_diag_product_matcher"
down_revision: str | None = "0047_ka_sq_curation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_VERDICT_CHECK = "diagnostic_sessions_verdict_valid"

# The live catalogue's match tags (operator-authored work descriptors). Slugs confirmed against the
# product seeds (0041 renamed ai-agreements -> understand-and-sign; 0045 seeded knowledge-assistant).
_MATCH_TAGS: dict[str, list[str]] = {
    "understand-and-sign": ["reading a contract or agreement before signing it"],
    "knowledge-assistant": [
        "answering repeated customer questions",
        "answering repeated staff questions",
    ],
}


def upgrade() -> None:
    # 1) products: add match_tags, backfill the live products, then drop match_facets.
    op.add_column(
        "products",
        sa.Column(
            "match_tags",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    products = sa.table(
        "products",
        sa.column("slug", sa.Text()),
        sa.column("match_tags", postgresql.JSONB()),
    )
    for slug, tags in _MATCH_TAGS.items():
        op.execute(
            products.update()
            .where(products.c.slug == slug)
            .values(match_tags=sa.cast(sa.literal(json.dumps(tags)), postgresql.JSONB))
        )
    op.drop_column("products", "match_facets")

    # 2) diagnostic_sessions: drop the verdict CHECK + column, and the controlled-vocabulary profile.
    op.drop_constraint(_VERDICT_CHECK, "diagnostic_sessions", type_="check")
    op.drop_column("diagnostic_sessions", "verdict")
    op.drop_column("diagnostic_sessions", "business_profile")

    # 3) user_product_match: drop the scorer's columns (presence of a row now means "fits").
    op.drop_column("user_product_match", "score")
    op.drop_column("user_product_match", "reasons")


def downgrade() -> None:
    # Reverse order. Schema is restored (the chain can replay); the old data is not.
    op.add_column(
        "user_product_match",
        sa.Column("reasons", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.add_column(
        "user_product_match",
        sa.Column("score", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.alter_column("user_product_match", "score", server_default=None)

    op.add_column(
        "diagnostic_sessions",
        sa.Column("business_profile", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "diagnostic_sessions",
        sa.Column("verdict", sa.String(length=24), nullable=True),
    )
    op.create_check_constraint(
        _VERDICT_CHECK,
        "diagnostic_sessions",
        "verdict is null or verdict in ('strong_fit','fit_document_first','needs_checking','probably_not')",
    )

    op.add_column(
        "products",
        sa.Column(
            "match_facets",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.drop_column("products", "match_tags")
