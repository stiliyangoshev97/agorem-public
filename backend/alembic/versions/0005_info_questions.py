"""info_questions: curated clickable Q&A for the open Info panel + seed (EN/IT)

Revision ID: 0005_info_questions
Revises: 0004_diagnostic_reuse
Create Date: 2026-06-03

The RAG chatbot corpus (info_documents / info_chunks with pgvector) is a later migration; its
embedding dimension is OpenAI text-embedding-3-small (1536) and lands with the chatbot slice.
"""
from __future__ import annotations

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_info_questions"
down_revision: str | None = "0004_diagnostic_reuse"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Curated, on-voice, dash-free seed. Price question redirects to the diagnostic, never a number.
_SEED: list[tuple[str, str, str]] = [
    (
        "what-is-agorem",
        "What is Agorem?",
        "Agorem builds custom software for your business, run by AI agents that do the actual work.\n\n"
        "Instead of one more tool you have to operate, you get software that handles a real task from "
        "start to finish. It begins with a free diagnostic that gives you an honest read on whether this "
        "would genuinely help you.",
    ),
    (
        "how-it-works",
        "How does it work?",
        "It starts with a free, conversational diagnostic.\n\n"
        "You answer a few questions about your business in your own words, and you get an honest "
        "assessment of whether custom AI agent software would help, including when it would not. If it is "
        "a fit, Stiliyan follows up personally to talk through what a build would look like.",
    ),
    (
        "what-does-it-cost",
        "How much does it cost?",
        "The honest answer is that it depends on the work, so there is no fixed price to quote here.\n\n"
        "Every build is scoped to your specific situation. The free diagnostic is where real numbers come "
        "from: once the work is understood, Stiliyan discusses it with you directly.",
    ),
    (
        "do-i-own-it",
        "Do I own what you build?",
        "Yes. What is built for your business is yours.\n\n"
        "The software is built around your work and your tools, and you are not locked into running it "
        "through us. Ownership and how it is deployed are part of the conversation after the diagnostic.",
    ),
    (
        "maintenance",
        "How does maintenance work?",
        "Custom software needs care over time, so maintenance is part of the model, not an afterthought.\n\n"
        "Your tools, your processes, and what the agents need to handle all change. Keeping the software "
        "working as they change is planned for, and Stiliyan walks you through how that works for your build.",
    ),
    (
        "who-is-behind",
        "Who is behind Agorem?",
        "Agorem is Stiliyan, who builds the software and is the person you talk to.\n\n"
        "There is no faceless support queue. The diagnostic is automated so it is free and available any "
        "time, but the real conversation and the work behind it are his.",
    ),
]

_SEED_IT: list[tuple[str, str, str]] = [
    (
        "what-is-agorem",
        "Cos'è Agorem?",
        "Agorem costruisce software su misura per la tua attività, gestito da agenti AI che svolgono il "
        "lavoro vero.\n\n"
        "Invece di un altro strumento da usare, ottieni un software che gestisce un compito reale "
        "dall'inizio alla fine. Si parte da una diagnosi gratuita che ti dà una lettura onesta su se "
        "questo ti aiuterebbe davvero.",
    ),
    (
        "how-it-works",
        "Come funziona?",
        "Si parte da una diagnosi gratuita e conversazionale.\n\n"
        "Rispondi ad alcune domande sulla tua attività con parole tue e ricevi una valutazione onesta su "
        "se un software con agenti AI ti aiuterebbe, anche quando non è così. Se c'è affinità, Stiliyan ti "
        "ricontatta personalmente per parlare di come sarebbe un progetto.",
    ),
    (
        "what-does-it-cost",
        "Quanto costa?",
        "La risposta onesta è che dipende dal lavoro, quindi non c'è un prezzo fisso da indicare qui.\n\n"
        "Ogni progetto è dimensionato sulla tua situazione specifica. La diagnosi gratuita è il punto da "
        "cui arrivano i numeri reali: una volta capito il lavoro, Stiliyan ne parla con te direttamente.",
    ),
    (
        "do-i-own-it",
        "Il software è mio?",
        "Sì. Ciò che viene costruito per la tua attività è tuo.\n\n"
        "Il software è costruito attorno al tuo lavoro e ai tuoi strumenti, e non sei vincolato a usarlo "
        "tramite noi. La proprietà e il modo in cui viene messo online fanno parte della conversazione "
        "dopo la diagnosi.",
    ),
    (
        "maintenance",
        "Come funziona la manutenzione?",
        "Il software su misura richiede cura nel tempo, quindi la manutenzione fa parte del modello, non "
        "è un ripensamento.\n\n"
        "I tuoi strumenti, i tuoi processi e ciò che gli agenti devono gestire cambiano nel tempo. "
        "Mantenere il software funzionante mentre cambiano è qualcosa che pianifichiamo, e Stiliyan ti "
        "spiega come funziona per il tuo progetto.",
    ),
    (
        "who-is-behind",
        "Chi c'è dietro Agorem?",
        "Agorem è Stiliyan, che costruisce il software ed è la persona con cui parli.\n\n"
        "Non c'è una coda di assistenza anonima. La diagnosi è automatica, così è gratuita e disponibile "
        "in qualsiasi momento, ma la conversazione vera e il lavoro dietro sono suoi.",
    ),
]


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


def upgrade() -> None:
    table = op.create_table(
        "info_questions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("locale", sa.String(2), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer_md", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("locale", "slug", name="uq_info_questions_locale_slug"),
    )
    op.bulk_insert(table, _rows())


def downgrade() -> None:
    op.drop_table("info_questions")
