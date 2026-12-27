"""info_questions: re-seed the clickable Q&A for the product-company pivot (EN/IT)

Revision ID: 0019_info_questions_pivot
Revises: 0018_subscriptions
Create Date: 2026-06-07

The 0005 seed still described the old custom-software studio model ("Agorem builds custom software",
"what a build would look like", "Stiliyan follows up personally", maintenance, ownership). This replaces
the six entries with product-company content: ready-made automations paid for with credits, the free
taste, the EUR 9.99/month subscription allowance, and the honest "nothing fits yet". Two slugs change
(`do-i-own-it` -> `what-can-it-do`, `maintenance` -> `no-fit`). Operator-editable at runtime via /admin;
this is just the seed. Re-ingest the chatbot corpus (`scripts/ingest_info.py --from-questions`) so the RAG
answers reflect the new content. Downgrade removes these rows (it does not restore the old studio seed
by design; reintroducing that copy would re-add the bug).
"""
from __future__ import annotations

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019_info_questions_pivot"
down_revision: str | None = "0018_subscriptions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Every slug this migration touches (old + new), removed first so the re-seed is idempotent.
_ALL_SLUGS: list[str] = [
    "what-is-agorem", "how-it-works", "what-does-it-cost", "who-is-behind",
    "do-i-own-it", "maintenance", "what-can-it-do", "no-fit",
]

_SEED: list[tuple[str, str, str]] = [
    (
        "what-is-agorem",
        "What is Agorem?",
        "Agorem is a small set of ready-made automations where AI agents do the work, paid for with "
        "credits.\n\n"
        "Each product takes one repetitive task off your hands. Try a product with free credits, then "
        "keep using the products with a subscription. Not sure which fits? The free diagnostic points you "
        "to the products that suit your business, or tells you honestly if none fit yet.",
    ),
    (
        "how-it-works",
        "How does it work?",
        "You pick a product and it does the work, paid for with credits.\n\n"
        "Configure a product once, then run it: press a button, share a link, or drop in a file, and the "
        "AI agent handles the task. New accounts get free credits to try one. If you are not sure where to "
        "start, the free diagnostic finds your fit.",
    ),
    (
        "what-does-it-cost",
        "How much does it cost?",
        "You start free, then a subscription is €9.99 a month for the credits the products use.\n\n"
        "Every new account gets free credits to try a product. After that, the monthly subscription gives "
        "you an allowance of credits that refreshes each month, and you can buy more credits if you ever "
        "need them. Each product shows its credit cost before you run it.",
    ),
    (
        "what-can-it-do",
        "What can the products do?",
        "Each product automates one kind of repetitive work, in one of three shapes.\n\n"
        "Some do the making for you, like drafts, posts, and summaries. Some answer the questions people "
        "keep asking, from a link you share. Some take a file you drop in and give back clean, structured "
        "output. The first product reads a contract you already have and lets you sign it, and the library "
        "keeps growing.",
    ),
    (
        "no-fit",
        "What if no product fits my business?",
        "Then Agorem tells you so, plainly.\n\n"
        "The free diagnostic gives you an honest read on which products fit, including an honest no when "
        "none fit yet. Nothing is pushed on you. As the library grows, the products that suit your "
        "business appear here, and you can check back any time.",
    ),
    (
        "who-is-behind",
        "Who is behind Agorem?",
        "Agorem is built by Stiliyan Goshev, one engineer who puts his name on every product.\n\n"
        "He builds the products and works in English and Italian, and keeps the whole thing honest and "
        "simple. No hype, just tools that do the work.",
    ),
]

_SEED_IT: list[tuple[str, str, str]] = [
    (
        "what-is-agorem",
        "Cos’è Agorem?",
        "Agorem è un piccolo insieme di automazioni pronte all’uso in cui sono gli agenti AI a lavorare, "
        "pagate con i crediti.\n\n"
        "Ogni prodotto ti toglie di mezzo un compito ripetitivo. Provi un prodotto con i crediti gratuiti, "
        "poi continui a usare i prodotti con un abbonamento. Non sai quale fa per te? La diagnosi gratuita "
        "ti indica i prodotti adatti alla tua attività, oppure ti dice con onestà se per ora nessuno è "
        "adatto.",
    ),
    (
        "how-it-works",
        "Come funziona?",
        "Scegli un prodotto e se ne occupa lui, pagandolo con i crediti.\n\n"
        "Configuri un prodotto una volta, poi lo avvii: premi un pulsante, condividi un link oppure carichi "
        "un file, e l’agente AI svolge il compito. I nuovi account ricevono crediti gratuiti per provarne "
        "uno. Se non sai da dove cominciare, la diagnosi gratuita trova quello adatto a te.",
    ),
    (
        "what-does-it-cost",
        "Quanto costa?",
        "Inizi gratis, poi l’abbonamento è €9.99 al mese per i crediti che i prodotti consumano.\n\n"
        "Ogni nuovo account riceve crediti gratuiti per provare un prodotto. Dopodiché, l’abbonamento "
        "mensile ti dà una dotazione di crediti che si rinnova ogni mese, e puoi acquistare altri crediti "
        "se mai ti servissero. Ogni prodotto mostra il suo costo in crediti prima che tu lo avvii.",
    ),
    (
        "what-can-it-do",
        "Cosa fanno i prodotti?",
        "Ogni prodotto automatizza un tipo di lavoro ripetitivo, in una di tre forme.\n\n"
        "Alcuni producono al posto tuo, come bozze, post e riassunti. Altri rispondono alle domande che ti "
        "vengono fatte di continuo, da un link che condividi. Altri ancora prendono un file che carichi e "
        "ti restituiscono un risultato ordinato e strutturato. Il primo prodotto legge un contratto che "
        "hai già e ti permette di firmarlo, e il catalogo continua a crescere.",
    ),
    (
        "no-fit",
        "E se nessun prodotto fa per la mia attività?",
        "Allora Agorem te lo dice, con chiarezza.\n\n"
        "La diagnosi gratuita ti dà una lettura onesta su quali prodotti sono adatti, compreso un no "
        "sincero quando ancora nessuno lo è. Non ti viene imposto nulla. Man mano che il catalogo cresce, "
        "qui compariranno i prodotti adatti alla tua attività, e puoi tornare a controllare quando vuoi.",
    ),
    (
        "who-is-behind",
        "Chi c’è dietro Agorem?",
        "Agorem è realizzato da Stiliyan Goshev, un ingegnere che mette il proprio nome su ogni "
        "prodotto.\n\n"
        "Costruisce i prodotti, lavora in inglese e in italiano e mantiene tutto onesto e semplice. Niente "
        "esagerazioni, solo strumenti che fanno il lavoro.",
    ),
]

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


def _rows() -> list[dict]:
    rows: list[dict] = []
    for locale, seed in (("en", _SEED), ("it", _SEED_IT)):
        for order, (slug, question, answer_md) in enumerate(seed):
            rows.append(
                {
                    "id": uuid.uuid4(),
                    "locale": locale,
                    "slug": slug,
                    "question": question,
                    "answer_md": answer_md,
                    "sort_order": order,
                    "is_active": True,
                }
            )
    return rows


def _delete_touched_slugs() -> None:
    op.execute(
        sa.text("DELETE FROM info_questions WHERE slug IN :slugs").bindparams(
            sa.bindparam("slugs", value=tuple(_ALL_SLUGS), expanding=True)
        )
    )


def upgrade() -> None:
    _delete_touched_slugs()  # idempotent: clear old + any prior run of the new set
    op.bulk_insert(_INFO_QUESTIONS, _rows())


def downgrade() -> None:
    # Remove the re-seeded rows. The old studio-era seed is intentionally not restored.
    _delete_touched_slugs()
