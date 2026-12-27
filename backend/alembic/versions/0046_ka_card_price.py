"""@fileoverview Show the Knowledge Assistant's per-question price (5 credits) on the catalogue card.

The product seeds a flat price of 0 because its real charges are the two dynamic app_settings points (embed
per ~1,000 chars + per question), so the card read "0 credits", which looks free. Set the displayed flat
price to the per-question credits (5) so the card reads "5 credits". Display only: the Knowledge Assistant
runs through its own charge paths (the generic product run 404s for it), so products.pricing never bills it.
(Revision id kept short: alembic_version.version_num is varchar(32).)
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0046_ka_card_price"
down_revision: str | None = "0045_knowledge_assistant"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "UPDATE products SET pricing = '{\"type\": \"flat\", \"credits\": 5}'::jsonb "
        "WHERE slug = 'knowledge-assistant'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE products SET pricing = '{\"type\": \"flat\", \"credits\": 0}'::jsonb "
        "WHERE slug = 'knowledge-assistant'"
    )
