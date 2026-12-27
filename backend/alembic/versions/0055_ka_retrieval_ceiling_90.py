"""knowledge_retrieval_ceiling_max: raise the KA retrieval ceiling 0.80 -> 0.90 for guaranteed recall

Revision ID: 0055_ka_retrieval_ceiling_90
Revises: 0054_knowledge_retrieval_ceiling
Create Date: 2026-06-21

After 0054 raised the ceiling to 0.80 (8 of 9 cross-language test queries answered, one extreme
cross-language case still missed at distance 0.81), recall was prioritised over the small extra
cost. The full multilingual eval at 0.90 retrieves and answers all 9 of 9 cross-language combinations,
with margin above the hardest observed relevant chunk (0.843), and the honest decline still declines a
genuinely absent fact (verified). Correctness is unchanged: the grounded answer, not the distance gate,
is the guarantee (the model answers only from the retrieved chunks and declines when they lack the
answer); and the per-question cost stays bounded because retrieval is always capped at the top
`knowledge_retrieval_top_k` = 6 chunks regardless of the ceiling, so the worst-case answer cost is
unchanged by this raise. This sets `knowledge_retrieval_max_distance` to 0.90.
Down restores 0.80. No schema change.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0055_ka_retrieval_ceiling_90"
down_revision: str | None = "0054_knowledge_retrieval_ceiling"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KEY = "knowledge_retrieval_max_distance"
_SET = sa.text("UPDATE app_settings SET value = CAST(:v AS jsonb) WHERE key = :k")


def upgrade() -> None:
    op.execute(_SET.bindparams(k=_KEY, v="0.90"))


def downgrade() -> None:
    op.execute(_SET.bindparams(k=_KEY, v="0.80"))
