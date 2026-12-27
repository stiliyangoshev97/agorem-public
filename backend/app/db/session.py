"""Async SQLAlchemy engine + session factory; per-request session that commits at the boundary."""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import get_settings

_settings = get_settings()

# Pool sized for concurrency — see ARCHITECTURE.md "Async & concurrency".
engine = create_async_engine(
    _settings.database_url,
    echo=False,
    pool_pre_ping=True,   # recycle stale connections (managed Postgres idles them out)
    pool_size=10,
    max_overflow=10,
    pool_recycle=3600,
)

async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,  # objects stay usable after commit
    autoflush=False,         # explicit flush only (repositories flush)
)


async def get_async_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request; commit on success, rollback on error.

    Repositories must `flush()`, never `commit()` — this boundary owns the transaction.
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
