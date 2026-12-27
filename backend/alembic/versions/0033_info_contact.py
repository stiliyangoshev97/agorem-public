"""info_questions: add a "How do I get in touch?" FAQ entry with contact@agorem.app (EN/IT)

Revision ID: 0033_info_contact
Revises: 0032_profile_consent
Create Date: 2026-06-15

The clickable FAQ had no contact route; contact@agorem.app lived only in the legal pages. This adds one
Q&A entry per locale pointing to it, appended after the existing six (sort_order 6). The FAQ is DB-seeded
and operator-editable at runtime via /admin; this is just the seed. Downgrade removes the entry.
"""
from __future__ import annotations

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033_info_contact"
down_revision: str | None = "0032_profile_consent"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SLUG = "how-to-contact"
_SORT_ORDER = 6

# EN + IT (calm, answer-first, dash-free; mirrors the contact wording already in the legal pages).
_SEED: dict[str, tuple[str, str]] = {
    "en": (
        "How do I get in touch?",
        "You can reach Agorem at contact@agorem.app.\n\n"
        "Write for any question about the service, your account, your data, or the products. We read every "
        "message and reply, in English or Italian.",
    ),
    "it": (
        "Come posso mettermi in contatto?",
        "Puoi scrivere ad Agorem a contact@agorem.app.\n\n"
        "Scrivici per qualsiasi domanda sul servizio, sul tuo account, sui tuoi dati o sui prodotti. "
        "Leggiamo ogni messaggio e rispondiamo, in italiano o in inglese.",
    ),
}

_INFO_QUESTIONS = sa.table(
    "info_questions",
    sa.column("id", postgresql.UUID(as_uuid=True)),
    sa.column("locale", sa.String),
    sa.column("slug", sa.String),
    sa.column("question", sa.Text),
    sa.column("answer_md", sa.Text),
    sa.column("sort_order", sa.Integer),
    sa.column("is_active", sa.Boolean),
)


def _delete_slug() -> None:
    op.execute(sa.text("DELETE FROM info_questions WHERE slug = :slug").bindparams(slug=_SLUG))


def upgrade() -> None:
    _delete_slug()  # idempotent: clear any prior run of this entry
    rows = [
        {
            "id": uuid.uuid4(),
            "locale": locale,
            "slug": _SLUG,
            "question": question,
            "answer_md": answer_md,
            "sort_order": _SORT_ORDER,
            "is_active": True,
        }
        for locale, (question, answer_md) in _SEED.items()
    ]
    op.bulk_insert(_INFO_QUESTIONS, rows)


def downgrade() -> None:
    _delete_slug()
