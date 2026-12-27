"""faq_refresh: seven questions, real products, worry-first order

Revision ID: 0069_faq_refresh
Revises: 0068_invoices_card_short
Create Date: 2026-06-26

A review of the clickable Q&A (the `info` floating panel): the count was
not the problem, one outdated answer and one redundant question were. This:
  - DELETES "How does it work?" (its one idea, set up once then a button / link /
    file, folds into the capabilities answer).
  - REWRITES "What can the products do?" to the real three products as a list
    (the old answer described a drafting product that no longer exists, and
    named only the contract one). Naming the three concretely goes slightly stale
    when a fourth ships, which is fine: a new product is itself a migration.
  - Fixes the no-fit opener (led with "Then ..."), tightens the cost answer
    (the price stays: a cost FAQ is the one place price belongs), trims a
    redundancy in the who-is-behind answer.
  - REORDERS the seven survivors into a worry-first funnel: what is it, what can
    it do, what it costs, what if I cancel, what if nothing fits, who is behind
    it, how to reach a human.
The clickable Q&A is DB-seeded and edited in migrations (no in-dashboard editor),
so this is a content migration. downgrade() restores the prior wording, order,
and the deleted entry.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0069_faq_refresh"
down_revision: str | Sequence[str] | None = "0068_invoices_card_short"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# slug -> (sort_order, answer_md). answer_md None means reorder only (text unchanged).
_NEW: dict[str, tuple[int, str | None]] = {
    "what-is-agorem": (
        0,
        "Agorem is a small set of ready-made automations where AI agents do the work, paid for with "
        "credits.\n\n"
        "Each one handles a task you would otherwise repeat by hand. If you are not sure which fits your "
        "business, a free diagnostic points you to it.",
    ),
    "what-can-it-do": (
        1,
        "Each product takes one repetitive task off your hands. Today there are three:\n\n"
        "- **Understand and Sign** reads a contract you already have, explains it in plain words, and lets "
        "you sign it in your browser.\n"
        "- **Knowledge Assistant** answers your customers or staff from a link you share, using only the "
        "information you give it.\n"
        "- **Invoices to Spreadsheet** turns the invoices and receipts you drop in into rows in a "
        "spreadsheet you can download.\n\n"
        "You set a product up once, then run it whenever you need it: press a button, share a link, or drop "
        "in a file. The library keeps growing.",
    ),
    "what-does-it-cost": (
        2,
        "You start free, then a subscription is EUR 9.99 a month, with a yearly option that is three months "
        "free.\n\n"
        "Every new account gets free credits to try a product. The subscription gives you an allowance of "
        "credits that refreshes each period, and you can buy more anytime. Each product shows its credit "
        "cost before you run it.",
    ),
    "no-fit": (
        4,
        "It tells you honestly. The diagnostic reads what you describe and points you to the products that "
        "fit, or says plainly when none fit yet.\n\n"
        "Nothing is pushed on you, and you can check back any time.",
    ),
    "who-is-behind": (
        5,
        "Agorem is built by Stiliyan Goshev, one engineer who makes every product himself and puts his name "
        "on it.\n\n"
        "When something needs fixing, you know exactly who answers.",
    ),
    "how-to-contact": (6, None),
}

# slug -> (sort_order, answer_md) as they are before this migration (for downgrade).
_OLD: dict[str, tuple[int, str | None]] = {
    "what-is-agorem": (
        0,
        "Agorem is a small set of ready-made automations where AI agents do the work, paid for with "
        "credits.\n\n"
        "Each product takes one repetitive task off your hands. You pick a product and run it. If you are "
        "not sure which one suits your business, a free diagnostic points you to it.",
    ),
    "what-can-it-do": (
        4,
        "Each product takes on one kind of repetitive work.\n\n"
        "Some draft what you write every week, like posts, replies, and summaries. Some answer the "
        "questions customers keep asking, from a link you share. Some read a file you drop in, like a "
        "contract, and hand back a clear, structured summary. The first product reads a contract you "
        "already have and lets you sign it, and the library keeps growing.",
    ),
    "what-does-it-cost": (
        2,
        "You start free, then a subscription is EUR 9.99 a month, with a yearly option that is three months "
        "free.\n\n"
        "Every new account gets free credits to try a product. After that, the subscription is how you use "
        "the products: it gives you an allowance of credits that refreshes each period, and you can buy "
        "more anytime. Each product shows its credit cost before you run it.",
    ),
    "no-fit": (
        5,
        "Then the diagnostic says so, plainly.\n\n"
        "It reads what you describe and points you to the products that fit, or tells you when none fit "
        "yet. Nothing is pushed on you. As the library grows, the products that suit your business show up "
        "here, so you can check back any time.",
    ),
    "who-is-behind": (
        6,
        "Agorem is built by Stiliyan Goshev, one engineer who puts his name on every product.\n\n"
        "He builds each product himself. When something needs fixing, you know exactly who answers.",
    ),
    "how-to-contact": (7, None),
}

# The deleted entry, restored on downgrade.
_HOW_IT_WORKS = (
    1,
    "How does it work?",
    "You set a product up once, then run it whenever you need it.\n\n"
    "Press a button, share a link, or drop in a file, and the AI agent does the task.",
)

_UPDATE_BOTH = sa.text("UPDATE info_questions SET sort_order = :o, answer_md = :a WHERE slug = :s")
_UPDATE_ORDER = sa.text("UPDATE info_questions SET sort_order = :o WHERE slug = :s")


def _apply(mapping: dict[str, tuple[int, str | None]]) -> None:
    for slug, (order, md) in mapping.items():
        if md is None:
            op.execute(_UPDATE_ORDER.bindparams(o=order, s=slug))
        else:
            op.execute(_UPDATE_BOTH.bindparams(o=order, a=md, s=slug))


def upgrade() -> None:
    op.execute(sa.text("DELETE FROM info_questions WHERE slug = 'how-it-works'"))
    _apply(_NEW)


def downgrade() -> None:
    _apply(_OLD)
    op.execute(
        sa.text(
            "INSERT INTO info_questions (id, slug, question, answer_md, sort_order, is_active) "
            "VALUES (gen_random_uuid(), 'how-it-works', :q, :a, :o, true) "
            "ON CONFLICT (slug) DO UPDATE SET question = excluded.question, "
            "answer_md = excluded.answer_md, sort_order = excluded.sort_order, is_active = true"
        ).bindparams(o=_HOW_IT_WORKS[0], q=_HOW_IT_WORKS[1], a=_HOW_IT_WORKS[2])
    )
