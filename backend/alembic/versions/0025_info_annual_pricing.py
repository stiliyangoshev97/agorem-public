"""info_questions: the cost answer now mentions the annual plan (three months free), EN + IT

Revision ID: 0025_info_annual_pricing
Revises: 0024_annual_subscription
Create Date: 2026-06-09

Product Document v14 adds an annual plan beside the monthly one (three months free). The clickable Q&A
"how much does it cost" still described monthly only, so the owner could not learn about the yearly saving
from the FAQ. This updates that one answer (slug `what-does-it-cost`, en + it) to state both options and
the saving plainly. Operator-editable at runtime via /admin; this is just the seed. The clickable Q&A uses
no AI, so there is no corpus to re-ingest. Downgrade restores the monthly-only answer.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025_info_annual_pricing"
down_revision: str | None = "0024_annual_subscription"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW = {
    "en": (
        "You start free, then a subscription is EUR 9.99 a month, with a yearly option that is three months "
        "free.\n\n"
        "Every new account gets free credits to try a product. After that, the subscription gives you an "
        "allowance of credits that refreshes each period, and you can buy more credits if you ever need "
        "them. The yearly plan costs the same as nine months, so you save three. Each product shows its "
        "credit cost before you run it."
    ),
    "it": (
        "Inizi gratis, poi l’abbonamento è EUR 9.99 al mese, con un’opzione annuale che ti regala tre "
        "mesi.\n\n"
        "Ogni nuovo account riceve crediti gratuiti per provare un prodotto. Dopodiché, l’abbonamento ti dà "
        "una dotazione di crediti che si rinnova a ogni periodo, e puoi acquistare altri crediti se mai ti "
        "servissero. Il piano annuale costa come nove mesi, quindi ne risparmi tre. Ogni prodotto mostra il "
        "suo costo in crediti prima che tu lo avvii."
    ),
}
_OLD = {
    "en": (
        "You start free, then a subscription is €9.99 a month for the credits the products use.\n\n"
        "Every new account gets free credits to try a product. After that, the monthly subscription gives "
        "you an allowance of credits that refreshes each month, and you can buy more credits if you ever "
        "need them. Each product shows its credit cost before you run it."
    ),
    "it": (
        "Inizi gratis, poi l’abbonamento è €9.99 al mese per i crediti che i prodotti consumano.\n\n"
        "Ogni nuovo account riceve crediti gratuiti per provare un prodotto. Dopodiché, l’abbonamento "
        "mensile ti dà una dotazione di crediti che si rinnova ogni mese, e puoi acquistare altri crediti "
        "se mai ti servissero. Ogni prodotto mostra il suo costo in crediti prima che tu lo avvii."
    ),
}

_UPDATE = sa.text(
    "UPDATE info_questions SET answer_md = :answer WHERE slug = 'what-does-it-cost' AND locale = :locale"
)


def _apply(values: dict[str, str]) -> None:
    for locale, answer in values.items():
        op.execute(_UPDATE.bindparams(answer=answer, locale=locale))


def upgrade() -> None:
    _apply(_NEW)


def downgrade() -> None:
    _apply(_OLD)
