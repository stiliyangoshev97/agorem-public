"""Knowledge Assistant: the owner's 1:1 hosted assistant, its sources, embedded chunks, and billing rows.

One `KnowledgeAssistant` per account (UNIQUE on user_id). The owner drops in `KnowledgeSource`s (PDF, DOCX,
or pasted text); each source's extracted prose is chunked into `KnowledgeChunk`s, embedded once with OpenAI
(retrieval only), and stored as a pgvector `Vector(1536)` with an HNSW cosine index. Visitors ask over the
public token link; each answer spends the OWNER's credits. `KnowledgeQuestion` is deliberately CONTENT-FREE
(no question/answer text ever): it exists only to make the per-question charge crash-safe (the boot sweep
credit-backs a stranded one) and to count the per-assistant daily cap. The asker's conversation lives only
in the browser. Embed + question both follow charge-then-execute-then-settle, mirroring ContractEvaluation.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin

_EMBEDDING_DIM = 1536  # OpenAI text-embedding-3-small; must match core/embeddings + migration 0045


class KnowledgeAssistant(UUIDMixin, TimestampMixin, Base):
    """One owner's assistant (1:1 with the user). Holds the share token, the optional room password, and
    the suggested questions. `password_hash` null means the link is open; bumping `password_version` on any
    set/change/clear invalidates every issued room pass at once (everyone is locked out)."""

    __tablename__ = "knowledge_assistants"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    # The shareable link token (a high-entropy secrets.token_urlsafe). Stored in plaintext, not hashed:
    # it is a capability URL the owner intentionally distributes (not a password — the room password is
    # bcrypt), and the owner must be able to read his own link back at any time. Rotated on regenerate.
    public_token: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)  # bcrypt; null = open link
    password_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    suggested_questions: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    sources_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    total_chars: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))


class KnowledgeSource(UUIDMixin, Base):
    """One dropped-in document or text block. Each is embedded on its own (incremental: only the changed
    source is charged). Lifecycle mirrors a product run: pending -> running (charged) -> succeeded/failed."""

    __tablename__ = "knowledge_sources"
    __table_args__ = (
        CheckConstraint("kind in ('pdf','docx','text')", name="knowledge_sources_kind_valid"),
        CheckConstraint(
            "status in ('pending','running','succeeded','failed')",
            name="knowledge_sources_status_valid",
        ),
        Index("ix_knowledge_sources_assistant_created", "assistant_id", "created_at"),
        Index("ix_knowledge_sources_status", "status"),
    )

    assistant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge_assistants.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)  # pdf | docx | text
    filename: Mapped[str | None] = mapped_column(Text, nullable=True)  # null for pasted text
    content_text: Mapped[str] = mapped_column(Text, nullable=False)  # extracted/sanitised prose (re-chunk source)
    content_sha256: Mapped[str] = mapped_column(Text, nullable=False)  # dedup / change detection
    chars: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending", server_default="pending")
    cost_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    credit_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("credit_transactions.id", ondelete="SET NULL"), nullable=True
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KnowledgeChunk(UUIDMixin, Base):
    """One retrievable, embedded piece of a source. `assistant_id` is denormalised so retrieval filters by
    assistant without a join. `embedding` is the OpenAI 1536-dim vector; an HNSW vector_cosine_ops index
    (created in migration 0045) backs the cosine top-k query."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        Index("ix_knowledge_chunks_assistant", "assistant_id"),
        Index("ix_knowledge_chunks_source", "source_id"),
        # The HNSW cosine ANN index on `embedding` is created in the migration (raw SQL), not here.
    )

    source_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="CASCADE"), nullable=False
    )
    assistant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("knowledge_assistants.id", ondelete="CASCADE"), nullable=False
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    chars: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(_EMBEDDING_DIM), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class KnowledgeQuestion(UUIDMixin, Base):
    """CONTENT-FREE per-question billing + cap + crash-safety row. It stores NO question or answer text,
    only the charge lifecycle (so the boot sweep can credit-back a stranded one) and the timestamp (so the
    per-assistant daily cap can be counted). Purged after `knowledge_question_row_retention_days`."""

    __tablename__ = "knowledge_questions"
    __table_args__ = (
        CheckConstraint(
            "status in ('pending','running','succeeded','failed')",
            name="knowledge_questions_status_valid",
        ),
        Index("ix_knowledge_questions_assistant_created", "assistant_id", "created_at"),
        Index("ix_knowledge_questions_status", "status"),
    )

    assistant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("knowledge_assistants.id", ondelete="CASCADE"), nullable=False
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending", server_default="pending")
    cost_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    credit_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("credit_transactions.id", ondelete="SET NULL"), nullable=True
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
