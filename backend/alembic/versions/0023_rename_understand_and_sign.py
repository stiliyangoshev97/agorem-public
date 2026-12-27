"""rename the ai-agreements product display title to "Understand and Sign" / "Capisci e firma"

Revision ID: 0023_rename_understand_and_sign
Revises: 0022_agreement_annotations
Create Date: 2026-06-08

"AI Agreements" named a category, not the outcome, so it told the owner nothing. The product does two
plain things on a contract he already has: understand it, then sign it. The display name now says exactly
that. This is a display-only change: only `products.content.{en,it}.title` moves (via jsonb_set, so
`.what` / `.who` and the rest of the blob are untouched). The slug stays `ai-agreements` (the registry
key, route, ownership joins, and i18n key prefix all key off it and are never shown to the owner), so no
code, schema, or i18n key changes are needed. Downgrade restores "AI Agreements".
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023_rename_understand_and_sign"
down_revision: str | None = "0022_agreement_annotations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EN_TITLE = "Understand and Sign"
_IT_TITLE = "Capisci e firma"
_OLD_TITLE = "AI Agreements"

_SET_TITLES = sa.text(
    "UPDATE products SET content = "
    "jsonb_set(jsonb_set(content, '{en,title}', to_jsonb(CAST(:en AS text))), "
    "'{it,title}', to_jsonb(CAST(:it AS text))) "
    "WHERE slug = 'ai-agreements'"
)


def upgrade() -> None:
    op.execute(_SET_TITLES.bindparams(en=_EN_TITLE, it=_IT_TITLE))


def downgrade() -> None:
    op.execute(_SET_TITLES.bindparams(en=_OLD_TITLE, it=_OLD_TITLE))
