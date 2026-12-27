"""knowledge_assistant: the second product — capped RAG over the owner's sources, a public ask link

Revision ID: 0045_knowledge_assistant
Revises: 0044_faq_refresh
Create Date: 2026-06-19

Creates the four Knowledge Assistant tables: knowledge_assistants (1:1 with users), knowledge_sources
(one per dropped-in document/text), knowledge_chunks (the embedded, retrievable pieces; pgvector
Vector(1536) + an HNSW cosine ANN index), and knowledge_questions (CONTENT-FREE: per-question billing +
cap + crash-safety only, never the question/answer text). Seeds the knowledge-assistant catalogue row
(status coming_soon; the operator promotes it) and the operator-tunable app_settings (the
credit prices + the RAG caps). Embedding dimension 1536 = OpenAI text-embedding-3-small; must match
core/embeddings + the KnowledgeChunk model. Migration 0006 (pgvector) still replays.

downgrade() drops the seeded settings, the product row, and the four tables (with their indexes).
"""
from __future__ import annotations

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0045_knowledge_assistant"
down_revision: str | None = "0044_faq_refresh"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EMBEDDING_DIM = 1536

# Operator-set defaults (idempotently seeded; the operator tunes them later in app_settings).
# Credit prices: 5 cr/question, 1 cr per ~1000 chars embed.
_SETTINGS: dict[str, str] = {
    "knowledge_question_credits": "5",            # the OWNER pays per asker question
    "knowledge_embed_credits_per_unit": "1",      # 1 credit per knowledge_embed_unit_chars (round up)
    "knowledge_embed_unit_chars": "1000",
    "knowledge_sources_max": "20",                # per account
    "knowledge_total_chars_max": "200000",        # per account
    "knowledge_source_max_bytes": "5242880",      # 5 MiB per upload
    "knowledge_source_max_chars": "50000",        # extracted text per source
    "knowledge_paste_max_chars": "50000",
    "knowledge_chunk_chars": "1500",
    "knowledge_chunk_overlap_chars": "200",
    "knowledge_retrieval_top_k": "6",
    "knowledge_retrieval_max_distance": "0.55",   # cosine distance ceiling for a chunk to count as relevant
    "knowledge_suggested_questions_count": "5",
    "knowledge_question_cap_per_day": "500",      # per assistant (public-link abuse bound)
    "knowledge_question_max_chars": "1000",
    "knowledge_history_max_turns": "4",
    "knowledge_password_max_chars": "128",
    "knowledge_room_pass_ttl_hours": "12",
    "knowledge_answer_max_tokens": "700",
    "knowledge_question_row_retention_days": "2",
}


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # ── knowledge_assistants (1:1 with users) ──
    op.create_table(
        "knowledge_assistants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("public_token", sa.Text(), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("password_version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "suggested_questions",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("sources_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_chars", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # ── knowledge_sources (one per dropped-in document/text) ──
    op.create_table(
        "knowledge_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "assistant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_assistants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=True),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("chars", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("cost_credits", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "credit_transaction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("credit_transactions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind in ('pdf','docx','text')", name="knowledge_sources_kind_valid"),
        sa.CheckConstraint(
            "status in ('pending','running','succeeded','failed')",
            name="knowledge_sources_status_valid",
        ),
    )
    op.create_index(
        "ix_knowledge_sources_assistant_created", "knowledge_sources", ["assistant_id", "created_at"]
    )
    op.create_index("ix_knowledge_sources_status", "knowledge_sources", ["status"])

    # ── knowledge_chunks (embedded, retrievable pieces; pgvector) ──
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "assistant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_assistants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("chars", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(_EMBEDDING_DIM), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_knowledge_chunks_assistant", "knowledge_chunks", ["assistant_id"])
    op.create_index("ix_knowledge_chunks_source", "knowledge_chunks", ["source_id"])
    # Cosine ANN index (hnsw: good recall, no training step; pgvector >= 0.5).
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding ON knowledge_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    # ── knowledge_questions (CONTENT-FREE: billing + cap + crash-safety only) ──
    op.create_table(
        "knowledge_questions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "assistant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_assistants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("cost_credits", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "credit_transaction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("credit_transactions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status in ('pending','running','succeeded','failed')",
            name="knowledge_questions_status_valid",
        ),
    )
    op.create_index(
        "ix_knowledge_questions_assistant_created", "knowledge_questions", ["assistant_id", "created_at"]
    )
    op.create_index("ix_knowledge_questions_status", "knowledge_questions", ["status"])

    # ── seed the knowledge-assistant product (after understand-and-sign) ──
    content = {
        "en": {
            "title": "Knowledge Assistant",
            "what": (
                "Drop in your information and share one link. It answers your customers, guests, or staff "
                "from what you gave it, any time, so the same questions stop coming back to you."
            ),
            "who": (
                "For owners who answer the same questions over and over and want one link that answers "
                "for them."
            ),
        },
    }
    # The two real charges read app_settings (embed + per question), not products.pricing; flat 0 here.
    pricing = {"type": "flat", "credits": 0}
    input_schema: dict = {"fields": []}  # dedicated page, not the generic run form
    match_facets = {
        "shapes": ["answer_for_me"],
        "capabilities": ["customer_qa", "staff_qa"],
        "min_volume_band": None,
        "requires_data_readiness": None,  # opt-in only; an owner can write his info down, so do not gate
        "requires_connectable_tools": False,
    }
    products = sa.table(
        "products",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("slug", sa.Text()),
        sa.column("content", postgresql.JSONB()),
        sa.column("pricing", postgresql.JSONB()),
        sa.column("input_schema", postgresql.JSONB()),
        sa.column("match_facets", postgresql.JSONB()),
        sa.column("is_active", sa.Boolean()),
        sa.column("status", sa.Text()),
        sa.column("sort_order", sa.Integer()),
    )
    op.execute(
        products.insert().values(
            id=uuid.uuid4(),
            slug="knowledge-assistant",
            content=sa.cast(sa.literal(json.dumps(content)), postgresql.JSONB),
            pricing=sa.cast(sa.literal(json.dumps(pricing)), postgresql.JSONB),
            input_schema=sa.cast(sa.literal(json.dumps(input_schema)), postgresql.JSONB),
            match_facets=sa.cast(sa.literal(json.dumps(match_facets)), postgresql.JSONB),
            is_active=True,
            status="coming_soon",  # operator promotes to beta/live from /admin
            sort_order=2,
        )
    )

    # ── idempotent app_settings seed (operator-set defaults) ──
    for key, raw in _SETTINGS.items():
        op.execute(
            sa.text(
                "INSERT INTO app_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
                "ON CONFLICT (key) DO NOTHING"
            ).bindparams(k=key, v=raw)
        )


def downgrade() -> None:
    for key in _SETTINGS:
        op.execute(sa.text("DELETE FROM app_settings WHERE key = :k").bindparams(k=key))
    op.execute("DELETE FROM products WHERE slug = 'knowledge-assistant'")

    op.drop_index("ix_knowledge_questions_status", table_name="knowledge_questions")
    op.drop_index("ix_knowledge_questions_assistant_created", table_name="knowledge_questions")
    op.drop_table("knowledge_questions")

    op.drop_index("ix_knowledge_chunks_embedding", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_source", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_assistant", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")

    op.drop_index("ix_knowledge_sources_status", table_name="knowledge_sources")
    op.drop_index("ix_knowledge_sources_assistant_created", table_name="knowledge_sources")
    op.drop_table("knowledge_sources")

    op.drop_table("knowledge_assistants")
