"""understand_and_sign_no_who: blank the product's "who" tagline (redundant)

Revision ID: 0052_understand_and_sign_no_who
Revises: 0051_drop_diagnostic_otp
Create Date: 2026-06-21

Display-only data change. The understand-and-sign product carried a "who" tagline
("For owners who sign everyday agreements and want to understand one before they sign it.")
seeded back in 0016. The product page and the catalogue card both render the stored value,
so the line showed in two places; on the page it sat above a scan note that already says the
same thing, and the legal-advice line is repeated honestly after every scan. This blanks
products.content.{en,it}.who for the product (via jsonb_set, so title/what and the rest of the
blob are untouched); the frontend guards an empty who so no blank line renders. Down restores
the original copy. No schema change.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052_understand_and_sign_no_who"
down_revision: str | None = "0051_drop_diagnostic_otp"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SLUG = "understand-and-sign"
_EN_WHO = "For owners who sign everyday agreements and want to understand one before they sign it."
_IT_WHO = "Per chi firma contratti di tutti i giorni e vuole capirli prima di firmare."

_SET_WHO = sa.text(
    "UPDATE products SET content = "
    "jsonb_set(jsonb_set(content, '{en,who}', to_jsonb(CAST(:en AS text))), "
    "'{it,who}', to_jsonb(CAST(:it AS text))) "
    "WHERE slug = :slug"
)


def upgrade() -> None:
    op.execute(_SET_WHO.bindparams(en="", it="", slug=_SLUG))


def downgrade() -> None:
    op.execute(_SET_WHO.bindparams(en=_EN_WHO, it=_IT_WHO, slug=_SLUG))
