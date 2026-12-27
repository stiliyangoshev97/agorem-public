"""DB access for the Knowledge Assistant: owner-scoped assistants + sources, the pgvector retrieval, the
content-free question rows, and the boot-sweep reads. Flush, never commit inside simple writes; the
service owns the commit boundary for the charge, and the embed/answer settle runs on its own fresh session.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.app_settings import AppSetting
from app.db.models.knowledge_assistant import (
    KnowledgeAssistant,
    KnowledgeChunk,
    KnowledgeQuestion,
    KnowledgeSource,
)
from app.db.models.product import Product
from app.db.models.user import User


class KnowledgeAssistantRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def flush(self) -> None:
        await self._session.flush()

    # ── settings / product / user ──
    async def get_setting(self, key: str) -> Any | None:
        return await self._session.scalar(select(AppSetting.value).where(AppSetting.key == key))

    async def get_product(self, slug: str) -> Product | None:
        return await self._session.scalar(select(Product).where(Product.slug == slug))

    async def get_user(self, user_id: uuid.UUID) -> User | None:
        return await self._session.scalar(select(User).where(User.id == user_id))

    # ── assistant ──
    async def get_assistant_for_user(
        self, user_id: uuid.UUID, *, fresh: bool = False
    ) -> KnowledgeAssistant | None:
        """Owner's assistant. `fresh=True` forces a re-read that overwrites the identity-map copy, so a
        denormalised counter updated on another (settle) session is reflected after the call."""
        stmt = select(KnowledgeAssistant).where(KnowledgeAssistant.user_id == user_id)
        if fresh:
            stmt = stmt.execution_options(populate_existing=True)
        return await self._session.scalar(stmt)

    async def lock_assistant_for_user(self, user_id: uuid.UUID) -> KnowledgeAssistant | None:
        """Row-locked owner read (FOR UPDATE): serialises concurrent source adds so the per-account caps +
        the denormalised counters cannot race."""
        return await self._session.scalar(
            select(KnowledgeAssistant).where(KnowledgeAssistant.user_id == user_id).with_for_update()
        )

    async def get_assistant_by_id(self, assistant_id: uuid.UUID) -> KnowledgeAssistant | None:
        return await self._session.scalar(
            select(KnowledgeAssistant).where(KnowledgeAssistant.id == assistant_id)
        )

    async def get_assistant_by_token(self, token: str) -> KnowledgeAssistant | None:
        if not token:
            return None
        return await self._session.scalar(
            select(KnowledgeAssistant).where(KnowledgeAssistant.public_token == token)
        )

    async def add_assistant(self, assistant: KnowledgeAssistant) -> KnowledgeAssistant:
        self._session.add(assistant)
        await self._session.flush()
        return assistant

    # ── sources ──
    async def add_source(self, source: KnowledgeSource) -> KnowledgeSource:
        self._session.add(source)
        await self._session.flush()
        return source

    async def get_source_by_id(self, source_id: uuid.UUID) -> KnowledgeSource | None:
        return await self._session.scalar(
            select(KnowledgeSource).where(KnowledgeSource.id == source_id)
        )

    async def get_source_for_assistant(
        self, source_id: uuid.UUID, assistant_id: uuid.UUID
    ) -> KnowledgeSource | None:
        return await self._session.scalar(
            select(KnowledgeSource).where(
                KnowledgeSource.id == source_id, KnowledgeSource.assistant_id == assistant_id
            )
        )

    async def list_sources(self, assistant_id: uuid.UUID) -> list[KnowledgeSource]:
        return list(
            await self._session.scalars(
                select(KnowledgeSource)
                .where(KnowledgeSource.assistant_id == assistant_id)
                .order_by(KnowledgeSource.created_at.desc())
            )
        )

    async def list_succeeded_sources(self, assistant_id: uuid.UUID) -> list[KnowledgeSource]:
        return list(
            await self._session.scalars(
                select(KnowledgeSource)
                .where(
                    KnowledgeSource.assistant_id == assistant_id,
                    KnowledgeSource.status == "succeeded",
                )
                .order_by(KnowledgeSource.created_at.desc())
            )
        )

    async def delete_source(self, source_id: uuid.UUID) -> None:
        """Remove a source and its chunks. Chunks are deleted explicitly (and the FK cascades too)."""
        await self._session.execute(
            delete(KnowledgeChunk).where(KnowledgeChunk.source_id == source_id)
        )
        await self._session.execute(delete(KnowledgeSource).where(KnowledgeSource.id == source_id))

    async def delete_chunks_for_source(self, source_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(KnowledgeChunk).where(KnowledgeChunk.source_id == source_id)
        )

    # ── chunks / retrieval ──
    async def add_chunks(self, chunks: list[KnowledgeChunk]) -> None:
        self._session.add_all(chunks)
        await self._session.flush()

    async def retrieve(
        self, assistant_id: uuid.UUID, query_vector: list[float], *, top_k: int
    ) -> list[tuple[str, float]]:
        """The top_k nearest chunks of THIS assistant by cosine distance (the HNSW index backs it). Returns
        (content, distance) ascending; the service keeps only those within the distance ceiling."""
        distance = KnowledgeChunk.embedding.cosine_distance(query_vector).label("distance")
        rows = await self._session.execute(
            select(KnowledgeChunk.content, distance)
            .where(
                KnowledgeChunk.assistant_id == assistant_id,
                KnowledgeChunk.embedding.isnot(None),
            )
            .order_by(distance)
            .limit(top_k)
        )
        return [(content, float(dist)) for content, dist in rows.all()]

    async def gather_source_text(self, assistant_id: uuid.UUID, *, cap: int) -> str:
        """A capped concatenation of the succeeded sources' text, for the suggested-questions sample."""
        texts = list(
            await self._session.scalars(
                select(KnowledgeSource.content_text)
                .where(
                    KnowledgeSource.assistant_id == assistant_id,
                    KnowledgeSource.status == "succeeded",
                )
                .order_by(KnowledgeSource.created_at.asc())
            )
        )
        return "\n\n".join(texts)[:cap]

    # ── questions (content-free billing/cap rows) ──
    async def add_question(self, question: KnowledgeQuestion) -> KnowledgeQuestion:
        self._session.add(question)
        await self._session.flush()
        return question

    async def get_question_by_id(self, question_id: uuid.UUID) -> KnowledgeQuestion | None:
        return await self._session.scalar(
            select(KnowledgeQuestion).where(KnowledgeQuestion.id == question_id)
        )

    async def count_questions_since(self, assistant_id: uuid.UUID, since: datetime) -> int:
        """Questions for this assistant in the window (the per-assistant daily cap). Counts everything not
        failed-uncharged so a flood still trips the cap even while answers are in flight."""
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(KnowledgeQuestion)
                .where(
                    KnowledgeQuestion.assistant_id == assistant_id,
                    KnowledgeQuestion.created_at >= since,
                    KnowledgeQuestion.status != "failed",
                )
            )
            or 0
        )

    # ── boot sweep ──
    async def list_stranded_sources(self, *, older_than: datetime) -> list[KnowledgeSource]:
        return list(
            await self._session.scalars(
                select(KnowledgeSource).where(
                    KnowledgeSource.status.in_(("pending", "running")),
                    KnowledgeSource.cost_credits > 0,
                    KnowledgeSource.created_at < older_than,
                )
            )
        )

    async def list_stranded_questions(self, *, older_than: datetime) -> list[KnowledgeQuestion]:
        return list(
            await self._session.scalars(
                select(KnowledgeQuestion).where(
                    KnowledgeQuestion.status.in_(("pending", "running")),
                    KnowledgeQuestion.cost_credits > 0,
                    KnowledgeQuestion.created_at < older_than,
                )
            )
        )

    async def purge_question_rows(self, *, older_than: datetime) -> int:
        """Delete the content-free question rows past the short retention (they carry no text; only the
        ledger keeps the spend record). Returns the number removed."""
        result = await self._session.execute(
            delete(KnowledgeQuestion).where(KnowledgeQuestion.created_at < older_than)
        )
        return result.rowcount or 0
