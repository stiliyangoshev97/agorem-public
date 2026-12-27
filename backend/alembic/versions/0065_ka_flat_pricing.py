"""@fileoverview Knowledge Assistant: flat per-source price + cheaper per-question; retire the character meter.

The metered embed price ("1 credit per 1,000 chars") was opaque: the owner could not predict a source's cost until after
he added it, and the catalogue showed a meaningless "5 to 10 credits" range. Replaced with two predictable
fixed numbers:
  - knowledge_source_credits = 10: a FLAT price per source, the same for a file or pasted text, of ANY length
    (the per-character meter knowledge_embed_credits_per_unit / knowledge_embed_unit_chars is retired).
  - knowledge_question_credits 5 -> 2: cheaper per answer ("answers forever" should feel almost free).
The catalogue card shows ONE number like every other product: the Knowledge Assistant's products.pricing goes
from {credits:0} (the old metered-bills-via-app_settings placeholder, shown as the "5 to 10" range override)
to {credits:2} (the per-answer price). The frontend COST_RANGE special-case is removed in the same body of work.
Reversible. (Revision id kept short: version_num is varchar(32).)
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0065_ka_flat_pricing"
down_revision: str | None = "0064_agreement_sentto"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SLUG = "knowledge-assistant"


def _set_setting(key: str, value: str) -> None:
    op.execute(
        sa.text(
            "INSERT INTO app_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value"
        ).bindparams(k=key, v=value)
    )


def _delete_setting(key: str) -> None:
    op.execute(sa.text("DELETE FROM app_settings WHERE key = :k").bindparams(k=key))


def _set_card_credits(credits: int) -> None:
    op.execute(
        sa.text("UPDATE products SET pricing = CAST(:p AS jsonb) WHERE slug = :slug").bindparams(
            p=json.dumps({"type": "flat", "credits": credits}), slug=_SLUG
        )
    )


def upgrade() -> None:
    _set_setting("knowledge_source_credits", "10")  # the flat per-source price (length-blind)
    _set_setting("knowledge_question_credits", "2")  # cheaper per answer (was 5)
    _delete_setting("knowledge_embed_credits_per_unit")  # retire the per-character meter
    _delete_setting("knowledge_embed_unit_chars")
    _set_card_credits(2)  # the catalogue card now shows the per-answer number, like every other product


def downgrade() -> None:
    _delete_setting("knowledge_source_credits")
    _set_setting("knowledge_question_credits", "5")
    _set_setting("knowledge_embed_credits_per_unit", "1")
    _set_setting("knowledge_embed_unit_chars", "1000")
    _set_card_credits(0)
