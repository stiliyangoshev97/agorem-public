"""Remove Italian: drop the locale columns and strip the Italian half of stored content.

Revision ID: 0043_remove_italian_locale
Revises: 0042_info_model_c
Create Date: 2026-06-18

Agorem is English only now. This drops every `locale` column (users, auth_tokens, diagnostic_sessions,
agreements, contract_evaluations) and collapses info_questions to one row per slug (the Italian rows are
deleted and the unique constraint moves from (locale, slug) to (slug)). It also strips the `it` half from
the JSONB blobs that carried both languages: products.content, products.lifecycle_messages
(coming_soon / maintenance), and the site_announcement / site_maintenance app_settings messages.

Downgrade re-adds the columns (defaulting to 'en') and restores the (locale, slug) constraint; the deleted
Italian rows and stripped Italian text are not recoverable.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0043_remove_italian_locale"
down_revision: str | None = "0042_info_model_c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCALE_TABLES = ("users", "auth_tokens", "diagnostic_sessions", "agreements", "contract_evaluations")


def upgrade() -> None:
    # info_questions: keep only the English rows, then move the unique key off locale.
    op.execute(sa.text("DELETE FROM info_questions WHERE locale <> 'en'"))
    op.drop_constraint("uq_info_questions_locale_slug", "info_questions", type_="unique")
    op.drop_column("info_questions", "locale")
    op.create_unique_constraint("uq_info_questions_slug", "info_questions", ["slug"])

    for table in _LOCALE_TABLES:
        op.drop_column(table, "locale")

    # Strip the Italian half from the bilingual JSONB blobs (guarded so a missing key is a no-op).
    op.execute(sa.text("UPDATE products SET content = content - 'it' WHERE jsonb_exists(content, 'it')"))
    op.execute(
        sa.text(
            "UPDATE products SET lifecycle_messages = "
            "jsonb_set(lifecycle_messages, '{coming_soon}', (lifecycle_messages->'coming_soon') - 'it') "
            "WHERE jsonb_typeof(lifecycle_messages->'coming_soon') = 'object' "
            "AND jsonb_exists(lifecycle_messages->'coming_soon', 'it')"
        )
    )
    op.execute(
        sa.text(
            "UPDATE products SET lifecycle_messages = "
            "jsonb_set(lifecycle_messages, '{maintenance}', (lifecycle_messages->'maintenance') - 'it') "
            "WHERE jsonb_typeof(lifecycle_messages->'maintenance') = 'object' "
            "AND jsonb_exists(lifecycle_messages->'maintenance', 'it')"
        )
    )
    op.execute(
        sa.text(
            "UPDATE app_settings SET value = jsonb_set(value, '{message}', (value->'message') - 'it') "
            "WHERE key IN ('site_announcement', 'site_maintenance') "
            "AND jsonb_typeof(value->'message') = 'object' "
            "AND jsonb_exists(value->'message', 'it')"
        )
    )

    # Two seeded Q&A answers mentioned Italian ("works in English and Italian", "reply, in English or
    # Italian"); the app is English only now, so drop the bilingual clauses from the seeded answers.
    op.execute(
        sa.text(
            "UPDATE info_questions "
            "SET answer_md = replace(answer_md, 'works in English and Italian, and keeps', 'keeps') "
            "WHERE slug = 'who-is-behind'"
        )
    )
    op.execute(
        sa.text(
            "UPDATE info_questions "
            "SET answer_md = replace(answer_md, 'in English or Italian', 'in English') "
            "WHERE slug = 'how-to-contact'"
        )
    )


def downgrade() -> None:
    op.add_column(
        "users",
        sa.Column("locale", sa.String(length=2), nullable=False, server_default="en"),
    )
    op.add_column("auth_tokens", sa.Column("locale", sa.String(length=2), nullable=True))
    op.add_column(
        "diagnostic_sessions",
        sa.Column("locale", sa.String(length=2), nullable=False, server_default="en"),
    )
    op.add_column(
        "agreements",
        sa.Column("locale", sa.Text(), nullable=False, server_default="en"),
    )
    op.add_column(
        "contract_evaluations",
        sa.Column("locale", sa.Text(), nullable=False, server_default="en"),
    )

    op.drop_constraint("uq_info_questions_slug", "info_questions", type_="unique")
    op.add_column(
        "info_questions",
        sa.Column("locale", sa.String(length=2), nullable=False, server_default="en"),
    )
    op.create_unique_constraint("uq_info_questions_locale_slug", "info_questions", ["locale", "slug"])
