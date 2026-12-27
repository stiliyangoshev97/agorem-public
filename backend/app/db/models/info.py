"""Info ORM: the curated clickable Q&A.

The scoped RAG chatbot and its corpus (info_documents / info_chunks with pgvector embeddings) were
removed; Agorem is Anthropic-only. Only the operator-authored clickable Q&A remains here.
"""

from __future__ import annotations

from sqlalchemy import Boolean, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class InfoQuestion(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "info_questions"
    __table_args__ = (UniqueConstraint("slug", name="uq_info_questions_slug"),)

    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer_md: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
