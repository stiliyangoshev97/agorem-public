"""knowledge_assistant_no_who: blank the product's "who" tagline (redundant)

Revision ID: 0053_knowledge_assistant_no_who
Revises: 0052_understand_and_sign_no_who
Create Date: 2026-06-21

Display-only data change, mirroring 0052 for the knowledge-assistant product. The product
carried a "who" tagline ("For owners who answer the same questions over and over and want one
link that answers for them.") seeded in 0045. The catalogue card and the product page both render
the stored value, so the line showed on the products page directly under the "what" description
that already says the same thing. This blanks products.content.en.who for the product (via
jsonb_set, so title/what and the rest of the blob are untouched; the seed is English-only, with
no `it` key). The frontend already guards an empty who (added in 0052) so no blank line renders.
Down restores the original copy. No schema change.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0053_knowledge_assistant_no_who"
down_revision: str | None = "0052_understand_and_sign_no_who"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SLUG = "knowledge-assistant"
_EN_WHO = (
    "For owners who answer the same questions over and over and want one link that answers "
    "for them."
)

_SET_WHO = sa.text(
    "UPDATE products SET content = jsonb_set(content, '{en,who}', to_jsonb(CAST(:en AS text))) "
    "WHERE slug = :slug"
)


def upgrade() -> None:
    op.execute(_SET_WHO.bindparams(en="", slug=_SLUG))


def downgrade() -> None:
    op.execute(_SET_WHO.bindparams(en=_EN_WHO, slug=_SLUG))
