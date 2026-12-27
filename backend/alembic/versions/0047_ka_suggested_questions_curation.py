"""@fileoverview Reshape Knowledge Assistant suggested questions for owner curation.

`knowledge_assistants.suggested_questions` was a jsonb array of strings, regenerated (and overwritten) on
every source add. It becomes a jsonb array of {text, active} objects, owner-curated (edit / toggle on-off /
remove / add, capped at 6) and seeded only once. This migration reshapes existing rows in place (truncating
to the first 6) and idempotently seeds the per-question text cap setting. Display/transport changes for the
live streaming chat + cost clarity need no schema change. (Revision id kept short: version_num is varchar(32).)
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047_ka_sq_curation"
down_revision: str | None = "0046_ka_card_price"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MAX = 6
_SETTING_KEY = "knowledge_suggested_question_max_chars"
_SETTING_VALUE = "160"


def _decode(value: object) -> list:
    """asyncpg returns jsonb as a str; some drivers decode to a list. Handle both."""
    if value is None:
        return []
    if isinstance(value, str):
        try:
            return json.loads(value or "[]")
        except (json.JSONDecodeError, TypeError):
            return []
    return list(value) if isinstance(value, (list, tuple)) else []


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, suggested_questions FROM knowledge_assistants")
    ).fetchall()
    for row in rows:
        items = _decode(row[1])[:_MAX]
        reshaped: list[dict] = []
        for item in items:
            if isinstance(item, dict):
                text = str(item.get("text") or "").strip()
                active = bool(item.get("active", True))
            else:
                text, active = str(item or "").strip(), True
            if text:
                reshaped.append({"text": text, "active": active})
        bind.execute(
            sa.text(
                "UPDATE knowledge_assistants SET suggested_questions = CAST(:v AS jsonb) WHERE id = :id"
            ).bindparams(v=json.dumps(reshaped), id=row[0])
        )
    bind.execute(
        sa.text(
            "INSERT INTO app_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
            "ON CONFLICT (key) DO NOTHING"
        ).bindparams(k=_SETTING_KEY, v=_SETTING_VALUE)
    )


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, suggested_questions FROM knowledge_assistants")
    ).fetchall()
    for row in rows:
        items = _decode(row[1])
        active = [str(i.get("text")) for i in items if isinstance(i, dict) and i.get("active") and i.get("text")]
        inactive = [str(i.get("text")) for i in items if isinstance(i, dict) and not i.get("active") and i.get("text")]
        bind.execute(
            sa.text(
                "UPDATE knowledge_assistants SET suggested_questions = CAST(:v AS jsonb) WHERE id = :id"
            ).bindparams(v=json.dumps(active + inactive), id=row[0])
        )
    bind.execute(sa.text("DELETE FROM app_settings WHERE key = :k").bindparams(k=_SETTING_KEY))
