"""knowledge_retrieval_ceiling: raise the KA retrieval distance ceiling 0.55 -> 0.80

Revision ID: 0054_knowledge_retrieval_ceiling
Revises: 0053_knowledge_assistant_no_who
Create Date: 2026-06-21

A multilingual test (2026-06-21, 9 fictional business sources x English / Italian / Bulgarian)
found the seeded `knowledge_retrieval_max_distance` of 0.55 too strict: the chunk that actually
held a question's answer sat at a cosine distance of about 0.58 to 0.60 for same-language questions
and 0.42 to 0.84 for cross-language ones, while a genuinely absent fact sat at 0.73 (so present and
absent overlap and a distance gate alone cannot separate them). At 0.55 only 3 of 9 same-language and
6 of 18 cross-language test queries retrieved their answer; the assistant falsely declined facts that
were present, worst across languages, which undercuts the product's "answers in the asker's language"
promise. When retrieval was forced, every answer was correct and grounded.

This raises the ceiling to 0.80 (same-language fully served, most cross-language served). Correctness
is unchanged: the grounded answer node still answers only from the retrieved chunks and still declines
honestly when they do not contain the answer, so a more generous ceiling improves recall without
inviting a wrong answer. The value
is an operator-tunable `app_settings` number. Down restores 0.55. No schema change.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0054_knowledge_retrieval_ceiling"
down_revision: str | None = "0053_knowledge_assistant_no_who"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KEY = "knowledge_retrieval_max_distance"
_SET = sa.text("UPDATE app_settings SET value = CAST(:v AS jsonb) WHERE key = :k")


def upgrade() -> None:
    op.execute(_SET.bindparams(k=_KEY, v="0.80"))


def downgrade() -> None:
    op.execute(_SET.bindparams(k=_KEY, v="0.55"))
