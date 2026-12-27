"""drop the info RAG corpus (info_chunks + info_documents); the chatbot was removed

Revision ID: 0020_drop_info_corpus
Revises: 0019_info_questions_pivot
Create Date: 2026-06-07

The scoped Info chatbot and its OpenAI-embedding corpus were removed (Agorem is now Anthropic-only). The
clickable Q&A (`info_questions`) stays. This drops the corpus tables; the `vector` extension is left
installed (harmless, and 0006 still creates it on a fresh chain). Downgrade recreates the corpus tables +
their indexes exactly as 0006 did, so the chain stays reversible.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0020_drop_info_corpus"
down_revision: str | None = "0019_info_questions_pivot"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EMBEDDING_DIM = 1536


def upgrade() -> None:
    op.drop_index("ix_info_chunks_embedding", table_name="info_chunks")
    op.drop_index("ix_info_chunks_locale", table_name="info_chunks")
    op.drop_table("info_chunks")
    op.drop_table("info_documents")


def downgrade() -> None:
    # Recreate the corpus exactly as migration 0006 did (kept reversible; the extension already exists).
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "info_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("locale", sa.String(2), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "info_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("info_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("locale", sa.String(2), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(_EMBEDDING_DIM), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_info_chunks_locale", "info_chunks", ["locale"])
    op.execute(
        "CREATE INDEX ix_info_chunks_embedding ON info_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )
