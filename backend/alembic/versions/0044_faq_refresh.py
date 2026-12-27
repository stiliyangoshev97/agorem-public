"""Refresh the FAQ: drop the 'three shapes' framing and the 'no hype' tell, dedupe repeated answers.

Revision ID: 0044_faq_refresh
Revises: 0043_remove_italian_locale
Create Date: 2026-06-19

The info_questions FAQ had three problems: outdated positioning (the "three shapes" constraint and the
"No hype, just tools that do the work" self-praise, both removed from the rest of the site), and heavy
repetition (the free credits, the diagnostic, and the cancel rule were each explained in several
answers). This rewrites the eight answers so each question owns one idea, on the current product-company
voice. Content only, no schema change.

Downgrade restores the previous (post-0043, English) answers.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044_faq_refresh"
down_revision: str | None = "0043_remove_italian_locale"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_NEW: dict[str, str] = {
    "what-is-agorem": (
        "Agorem is a small set of ready-made automations where AI agents do the work, paid for with "
        "credits.\n\n"
        "Each product takes one repetitive task off your hands. You pick a product and run it. If you "
        "are not sure which one suits your business, a free diagnostic points you to it."
    ),
    "how-it-works": (
        "You set a product up once, then run it whenever you need it.\n\n"
        "Press a button, share a link, or drop in a file, and the AI agent does the task."
    ),
    "what-does-it-cost": (
        "You start free, then a subscription is EUR 9.99 a month, with a yearly option that is three "
        "months free.\n\n"
        "Every new account gets free credits to try a product. After that, the subscription is how you "
        "use the products: it gives you an allowance of credits that refreshes each period, and you can "
        "buy more anytime. Each product shows its credit cost before you run it."
    ),
    "credits-on-cancel": (
        "They stay yours. You need an active subscription to spend credits, so if your plan ends, your "
        "credits pause. They are never lost, and they work again the moment you subscribe again."
    ),
    "what-can-it-do": (
        "Each product takes on one kind of repetitive work.\n\n"
        "Some draft what you write every week, like posts, replies, and summaries. Some answer the "
        "questions customers keep asking, from a link you share. Some read a file you drop in, like a "
        "contract, and hand back a clear, structured summary. The first product reads a contract you "
        "already have and lets you sign it, and the library keeps growing."
    ),
    "no-fit": (
        "Then the diagnostic says so, plainly.\n\n"
        "It reads what you describe and points you to the products that fit, or tells you when none fit "
        "yet. Nothing is pushed on you. As the library grows, the products that suit your business show "
        "up here, so you can check back any time."
    ),
    "who-is-behind": (
        "Agorem is built by Stiliyan Goshev, one engineer who puts his name on every product.\n\n"
        "He builds each product himself. When something needs fixing, you know exactly who answers."
    ),
    "how-to-contact": (
        "You can reach Agorem at contact@agorem.app.\n\n"
        "Write with any question about the service, your account, your data, or the products. We read "
        "every message and reply."
    ),
}

_OLD: dict[str, str] = {
    "what-is-agorem": (
        "Agorem is a small set of ready-made automations where AI agents do the work, paid for with "
        "credits.\n\n"
        "Each product takes one repetitive task off your hands. Try a product with free credits, then "
        "keep using the products with a subscription. Not sure which fits? The free diagnostic points "
        "you to the products that suit your business, or tells you honestly if none fit yet."
    ),
    "how-it-works": (
        "You pick a product and it does the work, paid for with credits.\n\n"
        "Configure a product once, then run it: press a button, share a link, or drop in a file, and "
        "the AI agent handles the task. New accounts get free credits to try one. If you are not sure "
        "where to start, the free diagnostic finds your fit."
    ),
    "what-does-it-cost": (
        "You start free, then a subscription is EUR 9.99 a month, with a yearly option that is three "
        "months free.\n\n"
        "Every new account gets free credits to try a product once. After that, the subscription is how "
        "you use the products: it gives you an allowance of credits that refreshes each period, and you "
        "can buy more credits anytime if you need them. Your credits are yours and stay safe, and you "
        "use them while your subscription is active. If your plan ends, your credits pause and wait "
        "until you subscribe again. Each product shows its credit cost before you run it."
    ),
    "credits-on-cancel": (
        "They stay yours and safe. You need an active subscription to use credits, so when your plan "
        "ends your credits pause. They are never lost, and they work again the moment you subscribe "
        "again."
    ),
    "what-can-it-do": (
        "Each product automates one kind of repetitive work, in one of three shapes.\n\n"
        "Some do the making for you, like drafts, posts, and summaries. Some answer the questions "
        "people keep asking, from a link you share. Some take a file you drop in and give back clean, "
        "structured output. The first product reads a contract you already have and lets you sign it, "
        "and the library keeps growing."
    ),
    "no-fit": (
        "Then Agorem tells you so, plainly.\n\n"
        "The free diagnostic gives you an honest read on which products fit, including an honest no when "
        "none fit yet. Nothing is pushed on you. As the library grows, the products that suit your "
        "business appear here, and you can check back any time."
    ),
    "who-is-behind": (
        "Agorem is built by Stiliyan Goshev, one engineer who puts his name on every product.\n\n"
        "He builds the products and keeps the whole thing honest and simple. No hype, just tools that "
        "do the work."
    ),
    "how-to-contact": (
        "You can reach Agorem at contact@agorem.app.\n\n"
        "Write for any question about the service, your account, your data, or the products. We read "
        "every message and reply, in English."
    ),
}


def _apply(mapping: dict[str, str]) -> None:
    conn = op.get_bind()
    for slug, answer in mapping.items():
        conn.execute(
            sa.text("UPDATE info_questions SET answer_md = :answer WHERE slug = :slug"),
            {"answer": answer, "slug": slug},
        )


def upgrade() -> None:
    _apply(_NEW)


def downgrade() -> None:
    _apply(_OLD)
