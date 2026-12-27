"""info_questions: state Model C (credits work while subscribed), EN + IT

Revision ID: 0042_info_model_c
Revises: 0041_understand_and_sign_rename
Create Date: 2026-06-17

Model C makes using any credits require an active subscription; on cancellation credits are preserved but
frozen (never destroyed) and unfreeze on resubscribe. The clickable Q&A (DB-driven, operator-editable) still
described the old model, so this updates the `what-does-it-cost` answer (en + it) and adds a new
`credits-on-cancel` entry that answers "what happens to my credits if I cancel" plainly. The new entry slots
in right after the cost question (sort_order 3); the entries below it shift down by one. The clickable Q&A
uses no AI, so there is no corpus to re-ingest. Downgrade removes the new entry, restores the order, and
reverts the cost answer to the pre-Model-C (0025) text.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042_info_model_c"
down_revision: str | None = "0041_understand_and_sign_rename"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# ── the cost answer, reworded for Model C (keeps the price: this is the cost FAQ, a plan surface) ──
_COST_NEW = {
    "en": (
        "You start free, then a subscription is EUR 9.99 a month, with a yearly option that is three months "
        "free.\n\n"
        "Every new account gets free credits to try a product once. After that, the subscription is how you "
        "use the products: it gives you an allowance of credits that refreshes each period, and you can buy "
        "more credits anytime if you need them. Your credits are yours and stay safe, and you use them while "
        "your subscription is active. If your plan ends, your credits pause and wait until you subscribe "
        "again. Each product shows its credit cost before you run it."
    ),
    "it": (
        "Inizi gratis, poi l’abbonamento è EUR 9.99 al mese, con un’opzione annuale che ti regala tre "
        "mesi.\n\n"
        "Ogni nuovo account riceve crediti gratuiti per provare un prodotto una volta. Dopodiché, è "
        "l’abbonamento a permetterti di usare i prodotti: ti dà una dotazione di crediti che si rinnova a "
        "ogni periodo, e puoi acquistare altri crediti quando ti servono. I tuoi crediti sono tuoi e restano "
        "al sicuro, e li usi finché il tuo abbonamento è attivo. Se il piano termina, i crediti si mettono in "
        "pausa e ti aspettano fino a quando ti riabboni. Ogni prodotto mostra il suo costo in crediti prima "
        "che tu lo avvii."
    ),
}
# the pre-Model-C answer (0025), restored on downgrade
_COST_OLD = {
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

# ── the new "what happens to my credits if I cancel" entry ──
_CANCEL_Q = {
    "en": "What happens to my credits if I cancel?",
    "it": "Cosa succede ai miei crediti se disdico?",
}
_CANCEL_A = {
    "en": (
        "They stay yours and safe. You need an active subscription to use credits, so when your plan ends "
        "your credits pause. They are never lost, and they work again the moment you subscribe again."
    ),
    "it": (
        "Restano tuoi e al sicuro. Per usare i crediti serve un abbonamento attivo, quindi quando il piano "
        "termina i crediti si mettono in pausa. Non vengono mai persi e tornano utilizzabili nel momento in "
        "cui ti riabboni."
    ),
}
_CANCEL_SORT = 3  # right after `what-does-it-cost` (sort_order 2)

_UPDATE_COST = sa.text(
    "UPDATE info_questions SET answer_md = :answer WHERE slug = 'what-does-it-cost' AND locale = :locale"
)
_SHIFT_DOWN = sa.text(f"UPDATE info_questions SET sort_order = sort_order + 1 WHERE sort_order >= {_CANCEL_SORT}")
_SHIFT_UP = sa.text(f"UPDATE info_questions SET sort_order = sort_order - 1 WHERE sort_order > {_CANCEL_SORT}")
_INSERT_CANCEL = sa.text(
    "INSERT INTO info_questions (id, locale, slug, question, answer_md, sort_order) "
    "VALUES (gen_random_uuid(), :locale, 'credits-on-cancel', :question, :answer, :sort_order)"
)
_DELETE_CANCEL = sa.text("DELETE FROM info_questions WHERE slug = 'credits-on-cancel'")


def upgrade() -> None:
    for locale, answer in _COST_NEW.items():
        op.execute(_UPDATE_COST.bindparams(answer=answer, locale=locale))
    op.execute(_SHIFT_DOWN)  # make room at sort_order 3
    for locale in ("en", "it"):
        op.execute(
            _INSERT_CANCEL.bindparams(
                locale=locale, question=_CANCEL_Q[locale], answer=_CANCEL_A[locale], sort_order=_CANCEL_SORT
            )
        )


def downgrade() -> None:
    op.execute(_DELETE_CANCEL)
    op.execute(_SHIFT_UP)  # close the gap the new entry left
    for locale, answer in _COST_OLD.items():
        op.execute(_UPDATE_COST.bindparams(answer=answer, locale=locale))
