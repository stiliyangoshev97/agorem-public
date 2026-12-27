"""DB access for Invoices to Spreadsheet: owner-scoped stacks, reads, and rows + app_settings reads.

Flush, never commit inside the simple writes; the service owns the commit boundary (the per-document
charge commits with status='running' in one transaction, then each read settles on its own fresh session,
mirroring AI Agreements). Reads are ownership-scoped (cross-user -> the service returns 404).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.db.models.app_settings import AppSetting
from app.db.models.invoice import InvoiceRead, InvoiceRow, InvoiceStack
from app.db.models.product import Product


class InvoicesToSpreadsheetRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def flush(self) -> None:
        await self._session.flush()

    async def get_setting(self, key: str) -> Any | None:
        return await self._session.scalar(select(AppSetting.value).where(AppSetting.key == key))

    async def get_product(self, slug: str) -> Product | None:
        """The catalogue row for the lifecycle gate (this product has its own run path)."""
        return await self._session.scalar(select(Product).where(Product.slug == slug))

    # ── stacks ──
    async def add_stack(self, stack: InvoiceStack) -> InvoiceStack:
        self._session.add(stack)
        await self._session.flush()
        return stack

    async def get_stack_for_user(self, stack_id: uuid.UUID, user_id: uuid.UUID) -> InvoiceStack | None:
        return await self._session.scalar(
            select(InvoiceStack).where(InvoiceStack.id == stack_id, InvoiceStack.user_id == user_id)
        )

    async def lock_stack_for_user(self, stack_id: uuid.UUID, user_id: uuid.UUID) -> InvoiceStack | None:
        """Row-locked owner read (FOR UPDATE): serialises confirm/append + the rows_count + ordinal
        reservation, so concurrent confirms or post-save edits cannot race the counter."""
        return await self._session.scalar(
            select(InvoiceStack)
            .where(InvoiceStack.id == stack_id, InvoiceStack.user_id == user_id)
            .with_for_update()
        )

    async def list_stacks(self, user_id: uuid.UUID) -> list[InvoiceStack]:
        return list(
            await self._session.scalars(
                select(InvoiceStack)
                .where(InvoiceStack.user_id == user_id)
                .order_by(InvoiceStack.updated_at.desc())
            )
        )

    async def count_stacks(self, user_id: uuid.UUID) -> int:
        return int(
            await self._session.scalar(
                select(func.count()).select_from(InvoiceStack).where(InvoiceStack.user_id == user_id)
            )
            or 0
        )

    async def delete_stack(self, stack: InvoiceStack) -> None:
        await self._session.delete(stack)  # cascades reads + rows via the FK
        await self._session.flush()

    # ── reads ──
    async def add_read(self, read: InvoiceRead) -> InvoiceRead:
        self._session.add(read)
        await self._session.flush()
        return read

    async def get_read(self, read_id: uuid.UUID) -> InvoiceRead | None:
        return await self._session.get(InvoiceRead, read_id)

    async def lock_read(self, read_id: uuid.UUID) -> InvoiceRead | None:
        """FOR UPDATE claim of a read row, so two concurrent confirm-to-read calls cannot both charge/run it.

        `source_bytes` stays deferred: an un-deferred SELECT here would repopulate the bytes onto the
        identity-mapped object the batch list already loaded deferred, pinning a whole batch's documents
        (up to 50 x 10 MB) in the request session. The charge loop only flips status/cost; the settle
        re-loads the bytes on its own fresh session."""
        return await self._session.scalar(
            select(InvoiceRead)
            .options(defer(InvoiceRead.source_bytes))
            .where(InvoiceRead.id == read_id)
            .with_for_update()
        )

    async def list_reads_for_batch(
        self, stack_id: uuid.UUID, batch_id: uuid.UUID, *, fresh: bool = False, include_source: bool = False
    ) -> list[InvoiceRead]:
        """Reads in a batch, oldest first. `fresh=True` forces a reload (populate_existing) so a caller that
        spawned background writes on other sessions sees the committed result, not its stale identity-map row.

        `source_bytes` (the held document, megabytes per read) is DEFERRED by default: the review poll calls
        this every 1.5s and must not drag a whole batch's documents out of Postgres per tick. Callers that
        READ the bytes pass `include_source=True`; setting the column (confirm/discard null it out) needs no
        load, so the default is safe for writers."""
        stmt = (
            select(InvoiceRead)
            .where(InvoiceRead.stack_id == stack_id, InvoiceRead.batch_id == batch_id)
            .order_by(InvoiceRead.created_at.asc())
        )
        if not include_source:
            stmt = stmt.options(defer(InvoiceRead.source_bytes))
        if fresh:
            stmt = stmt.execution_options(populate_existing=True)
        return list(await self._session.scalars(stmt))

    async def list_stranded_running_reads(self, *, older_than: datetime) -> list[InvoiceRead]:
        """Reads charged + flipped running but never settled past the cutoff (a crash mid-flight).

        `source_bytes` is deferred: this runs in the boot sweep, often right after an OOM crash, and the
        stranded rows are exactly the ones still holding their document bytes. Loading them would pull
        hundreds of MB during startup and could turn one OOM into a boot crash loop. The sweep only SETS
        the column to None, which needs no load."""
        return list(
            await self._session.scalars(
                select(InvoiceRead)
                .options(defer(InvoiceRead.source_bytes))
                .where(
                    InvoiceRead.status == "running",
                    InvoiceRead.created_at < older_than,
                )
            )
        )

    async def delete_abandoned_pending_reads(self, *, older_than: datetime) -> int:
        """Uploaded but never confirmed-to-read (pending, uncharged) past the review window; free the bytes."""
        result = await self._session.execute(
            delete(InvoiceRead).where(
                InvoiceRead.status == "pending",
                InvoiceRead.cost_credits == 0,
                InvoiceRead.created_at < older_than,
            )
        )
        return result.rowcount or 0

    async def clear_old_source_bytes(self, *, older_than: datetime) -> int:
        """Null the held document bytes on terminal reads past the review window (storage hygiene)."""
        result = await self._session.execute(
            update(InvoiceRead)
            .where(
                InvoiceRead.status.in_(("succeeded", "failed")),
                InvoiceRead.source_bytes.isnot(None),
                InvoiceRead.created_at < older_than,
            )
            .values(source_bytes=None)
        )
        return result.rowcount or 0

    # ── rows ──
    async def add_row(self, row: InvoiceRow) -> InvoiceRow:
        self._session.add(row)
        await self._session.flush()
        return row

    async def list_rows(
        self, stack_id: uuid.UUID, *, limit: int | None = None, offset: int = 0
    ) -> list[InvoiceRow]:
        stmt = (
            select(InvoiceRow)
            .where(InvoiceRow.stack_id == stack_id)
            .order_by(InvoiceRow.ordinal.asc())
        )
        if limit is not None:
            stmt = stmt.offset(max(0, offset)).limit(limit)
        return list(await self._session.scalars(stmt))

    async def count_rows(self, stack_id: uuid.UUID) -> int:
        return int(
            await self._session.scalar(
                select(func.count()).select_from(InvoiceRow).where(InvoiceRow.stack_id == stack_id)
            )
            or 0
        )

    async def get_row_for_stack(self, row_id: uuid.UUID, stack_id: uuid.UUID) -> InvoiceRow | None:
        return await self._session.scalar(
            select(InvoiceRow).where(InvoiceRow.id == row_id, InvoiceRow.stack_id == stack_id)
        )

    async def delete_row(self, row: InvoiceRow) -> None:
        await self._session.delete(row)
        await self._session.flush()

    async def max_ordinal(self, stack_id: uuid.UUID) -> int:
        return int(
            await self._session.scalar(
                select(func.coalesce(func.max(InvoiceRow.ordinal), 0)).where(InvoiceRow.stack_id == stack_id)
            )
            or 0
        )

    async def count_rows_from_reads(self, read_ids: list[uuid.UUID]) -> int:
        """How many confirmed rows already point at these reads, so confirm is idempotent (no double append)."""
        if not read_ids:
            return 0
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(InvoiceRow)
                .where(InvoiceRow.source_read_id.in_(read_ids))
            )
            or 0
        )
