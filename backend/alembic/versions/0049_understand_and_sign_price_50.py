"""@fileoverview Lower the Understand and Sign price from 80 to 50 credits.

80 credits allowed only 15 readings inside the 1,200 monthly allowance. 50 credits allows 24, while keeping
the product on Sonnet so the contract reading stays thorough (the predatory-contract test showed Haiku misses the liability/IP/indemnity traps).
The price lives in two places, both updated: `app_settings.aiagreements_evaluate_credits` (the charge the
scan reads) and `products.pricing` (the catalogue display). The free taste (`free_pass_credits`) stays 80.
Reversible. (Revision id kept short: version_num is varchar(32).)
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049_us_price_50"
down_revision: str | None = "0048_diag_product_matcher"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SLUG = "understand-and-sign"
_SETTING = "aiagreements_evaluate_credits"
_NEW_CREDITS = 50
_OLD_CREDITS = 80


def _set_price(credits: int) -> None:
    op.execute(
        sa.text(
            "UPDATE app_settings SET value = CAST(:v AS jsonb) WHERE key = :k"
        ).bindparams(v=str(credits), k=_SETTING)
    )
    op.execute(
        sa.text(
            "UPDATE products SET pricing = CAST(:p AS jsonb) WHERE slug = :slug"
        ).bindparams(p=json.dumps({"type": "flat", "credits": credits}), slug=_SLUG)
    )


def upgrade() -> None:
    _set_price(_NEW_CREDITS)


def downgrade() -> None:
    _set_price(_OLD_CREDITS)
