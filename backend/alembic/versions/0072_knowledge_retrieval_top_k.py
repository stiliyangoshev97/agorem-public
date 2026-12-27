"""knowledge_retrieval_top_k: raise the KA retrieval fan-out 6 -> 10

Revision ID: 0072_knowledge_retrieval_top_k
Revises: 0071_diagnostic_unclear_strikes
Create Date: 2026-07-07

A live founder-question test (2026-07-07, against the real Brand Book + Marketing Plan sources) found the
Knowledge Assistant naming the founder for a direct question ("what is the founder's name") but honestly
declining the SAME fact for a paraphrase ("who created agorem"). Cause: exactly one chunk holds the name
("Agorem is built by Stiliyan Goshev"); it sits at cosine distance ~0.62 to 0.69 (far under the live 0.90
ceiling) but ranks 1st for the direct question and 7th for a paraphrase, so `top_k = 6` chopped it off for
the paraphrase. The distance ceiling was NOT the gate here (already very loose at 0.90 after 0054 + 0055),
the fan-out was.

Raising `knowledge_retrieval_top_k` to 10 keeps the name-bearing chunk in the candidate set across
phrasings, so the answer is consistent regardless of wording. Correctness is unchanged: the grounded
answer node still answers only from the retrieved chunks and still declines honestly when they do not
contain the answer, and the 0.90 distance ceiling still gates chunk quality, so a wider fan-out improves
recall without inviting a wrong answer. The value is
an operator-tunable `app_settings` number. Down restores 6. No schema change.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0072_knowledge_retrieval_top_k"
down_revision: str | None = "0071_diagnostic_unclear_strikes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KEY = "knowledge_retrieval_top_k"
_SET = sa.text("UPDATE app_settings SET value = CAST(:v AS jsonb) WHERE key = :k")


def upgrade() -> None:
    op.execute(_SET.bindparams(k=_KEY, v="10"))


def downgrade() -> None:
    op.execute(_SET.bindparams(k=_KEY, v="6"))
