"""Invoices to Spreadsheet business logic: stacks, the per-document charged read, review, and the sheet.

The unit of work is a STACK: one running sheet + one owner-defined set of columns + one purpose. The only
charge point is a document READ (Claude vision); creating/renaming/opening a stack, editing its columns,
validating a batch, correcting, confirming, downloading, emailing, and post-save fixes are all free.

Read lifecycle (per document, charge-then-execute-then-settle, mirroring AI Agreements):
  1. Validate + (image) downscale + store the prepared bytes as a `pending` invoice_reads row at batch time.
     A bad / over-cap / empty / wrong-type file is rejected per-file BEFORE any charge (the file is never
     rendered). Nothing is charged here.
  2. On confirm-to-read: for each pending read, CHARGE in one short transaction (credits.spend, idempotent
     per read) committed together with status='running' (never a charged-but-pending-forever row).
     Insufficient/frozen with nothing charged -> 402, the run gate.
  3. EXECUTE + SETTLE in the background, each read shielded on a FRESH session, wall-clock capped.
     NO-AUTO-REFUND (0.97.0): a read that runs is charged on EVERY outcome (a thin result, an unreadable
     document, a system failure); the settle only persists the extracted fields / a failed status and NEVER
     credit-backs. The boot sweep resolves a stranded running read to failed, also without crediting back.

Confirm appends the candidate rows to the stack's `invoice_rows` (under the stack's fixed, owner-defined
columns) and clears the batch (the only charge already happened at the read). The columns are set when the
owner creates the stack and edited later by a free, no-read column edit; every read fills exactly those
columns (the deterministic ledger, 2026-06-24). There is no broad/open-ended pass and no add-field re-read.
"""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import UploadFile

from app.agents.hard_rules import dedash
from app.agents.invoice_extract.graph import invoice_extract_graph
from app.config import get_settings
from app.core import counters, jobs, uploads
from app.core.exceptions import (
    ConflictException,
    NotFoundException,
    PaymentException,
    RateLimitException,
    ValidationException,
)
from app.core.request_context import use_request_context
from app.core.sanitize import sanitize_text
from app.db.models.invoice import InvoiceRead, InvoiceRow, InvoiceStack
from app.db.models.product import Product
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.credits.credits_service import CreditsService
from app.features.invoices_to_spreadsheet import invoices_to_spreadsheet_emails as emails
from app.features.invoices_to_spreadsheet import invoices_to_spreadsheet_schemas as s
from app.features.invoices_to_spreadsheet import invoices_to_spreadsheet_xlsx as xlsx
from app.features.invoices_to_spreadsheet.constants import COLUMN_TYPES, INVOICES_TO_SPREADSHEET_SLUG
from app.features.invoices_to_spreadsheet.invoices_to_spreadsheet_repository import (
    InvoicesToSpreadsheetRepository,
)
from app.features.products import lifecycle

logger = logging.getLogger(__name__)

# Operator-tunable defaults; the live values come from app_settings (seeded by migration 0056,
# with invoices_pdf_max_pages lowered 15 -> 5 by migration 0062). The fallback used when a setting
# row is absent must match the live value, so the too_many_pages doorman holds even on an un-seeded DB.
_DEFAULTS: dict[str, int] = {
    "invoices_read_credits": 3,
    "invoices_extract_max_tokens": 6000,  # fits a multi-row statement (columnar JSON); one charge per read
    "invoices_batch_max_documents": 50,
    "invoices_stacks_max": 40,
    "invoices_rows_max": 20000,
    "invoices_rows_page": 100,  # the running-sheet page size (the on-screen list pages; download/email are full)
    "invoices_columns_max": 30,
    "invoices_pdf_max_bytes": 10_485_760,
    "invoices_image_max_bytes": 20_971_520,
    "invoices_pdf_max_pages": 5,  # invoices/receipts are short; a longer PDF is refused pre-charge (the doorman)
    "invoices_image_downscale_max_px": 2200,
    "invoices_stack_name_max_chars": 120,
    "invoices_column_label_max_chars": 60,
    "invoices_cell_max_chars": 500,
    "invoices_email_daily_max": 10,  # per-owner daily cap on emailing a stack's sheet (operator-tunable; bounds outbound fan-out)
}

_GRAPH_TIMEOUT = 120.0
_SUBSCRIPTION_GRAPH_TIMEOUT = 300.0  # subscription mode (local dev) runs the non-streaming CLI; give it room
_STRANDED_RUNNING_MINUTES = 15       # a running read should settle in seconds; longer means a crash
_REVIEW_RETENTION_HOURS = 24         # the batch review window; after it, drop abandoned uploads + held bytes
_READ_CONCURRENCY = 4                # bounded concurrent vision reads per batch


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _graph_timeout() -> float:
    return _SUBSCRIPTION_GRAPH_TIMEOUT if get_settings().claude_auth_mode == "subscription" else _GRAPH_TIMEOUT


def _int_setting(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _coerce_type(value: object) -> str:
    return value if value in COLUMN_TYPES else "text"  # type: ignore[comparison-overlap]


def _humanize(key: str) -> str:
    return re.sub(r"[_\s]+", " ", key or "").strip().capitalize() or "Field"


def _slugify(label: str) -> str:
    ascii_form = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode("ascii").lower()
    key = re.sub(r"[^a-z0-9]+", "_", ascii_form).strip("_")[:60]
    if key:
        return key
    import hashlib

    return "field_" + hashlib.md5(label.encode("utf-8")).hexdigest()[:8]


class InvoicesToSpreadsheetService:
    def __init__(
        self, repository: InvoicesToSpreadsheetRepository, *, credits: CreditsService
    ) -> None:
        self._repo = repository
        self._credits = credits

    # ── settings ──
    async def _setting(self, key: str) -> int:
        return _int_setting(await self._repo.get_setting(key), _DEFAULTS[key])

    # ── outbound email send cap (per owner, per day; operator-tunable, bounds fan-out) ──
    @staticmethod
    def _email_counter_key(user_id: uuid.UUID) -> str:
        return f"invoices:email:{user_id}:{_now():%Y-%m-%d}"

    async def _enforce_email_cap(self, user_id: uuid.UUID) -> None:
        cap = await self._setting("invoices_email_daily_max")
        if await counters.get(self._email_counter_key(user_id)) >= cap:
            raise RateLimitException(
                "You have reached today's sending limit. Please try again tomorrow.",
                code="email_daily_cap",
            )

    # ── lifecycle gate (this product has its own run path) ──
    async def _ensure_runnable(self, user: User) -> Product:
        product = await self._repo.get_product(INVOICES_TO_SPREADSHEET_SLUG)
        if product is None or not product.is_active:
            raise ConflictException("This product is not available yet.", code=lifecycle.NOT_LIVE_CODE)
        if not lifecycle.is_runnable(product, email=user.email):
            raise ConflictException("This product is not available yet.", code=lifecycle.conflict_code(product))
        return product

    # ── stacks ──
    async def list_stacks(self, *, user: User) -> s.StackListResponse:
        stacks = await self._repo.list_stacks(user.id)
        return s.StackListResponse(
            stacks=[
                s.StackSummary(
                    id=str(stack.id),
                    name=stack.name,
                    columns_count=len(stack.template or []),
                    rows_count=stack.rows_count,
                    updated_at=stack.updated_at,
                )
                for stack in stacks
            ],
            caps=s.StackCaps(
                batch_max_documents=await self._setting("invoices_batch_max_documents"),
                stacks_max=await self._setting("invoices_stacks_max"),
                rows_max=await self._setting("invoices_rows_max"),
                columns_max=await self._setting("invoices_columns_max"),
                pdf_max_bytes=await self._setting("invoices_pdf_max_bytes"),
                image_max_bytes=await self._setting("invoices_image_max_bytes"),
            ),
            costs=s.StackCosts(read_credits=await self._setting("invoices_read_credits")),
        )

    async def create_stack(
        self, *, user: User, name: str, columns: list[s.ColumnInput]
    ) -> s.StackBriefResponse:
        await self._ensure_runnable(user)
        clean = sanitize_text(name)[: await self._setting("invoices_stack_name_max_chars")].strip()
        if not clean:
            raise ValidationException("Give the stack a name.", code="name_required")
        cols = self._normalize_columns(
            columns,
            await self._setting("invoices_columns_max"),
            await self._setting("invoices_column_label_max_chars"),
        )
        if not cols:
            raise ValidationException("Add at least one column.", code="no_columns")
        cap = await self._setting("invoices_stacks_max")
        if await self._repo.count_stacks(user.id) >= cap:
            raise ConflictException(
                "You have reached the number of stacks an account can hold. Remove one to add another.",
                code="stack_cap",
            )
        stack = await self._repo.add_stack(
            InvoiceStack(id=uuid.uuid4(), user_id=user.id, name=clean, template=cols, rows_count=0)
        )
        await self._repo.commit()
        return s.StackBriefResponse(stack=self._stack_brief(stack))

    async def rename_stack(self, *, user: User, stack_id: str, name: str) -> s.StackBriefResponse:
        stack = await self._load_owned_stack(stack_id, user.id)
        clean = sanitize_text(name)[: await self._setting("invoices_stack_name_max_chars")].strip()
        if not clean:
            raise ValidationException("Give the stack a name.", code="name_required")
        stack.name = clean
        await self._repo.commit()
        return s.StackBriefResponse(stack=self._stack_brief(stack))

    async def edit_columns(
        self, *, user: User, stack_id: str, columns: list[s.ColumnInput]
    ) -> s.StackBriefResponse:
        """Add, rename, or remove a stack's columns (the fixed schema). Free: no read, no charge. Taken under
        the stack FOR UPDATE lock so it serialises with a read/confirm on the same stack. A rename keeps the
        column key (saved rows still map); an added column is blank on rows already saved; a removed column's
        value stays orphaned in the saved rows (not shown or exported). No backfill of existing rows in v1."""
        sid = self._parse_uuid(stack_id, "No such stack")
        stack = await self._repo.lock_stack_for_user(sid, user.id)
        if stack is None:
            raise NotFoundException("No such stack")
        cols = self._normalize_columns(
            columns,
            await self._setting("invoices_columns_max"),
            await self._setting("invoices_column_label_max_chars"),
        )
        if not cols:
            raise ValidationException("Keep at least one column.", code="no_columns")
        stack.template = cols
        await self._repo.commit()
        return s.StackBriefResponse(stack=self._stack_brief(stack))

    async def get_stack(
        self, *, user: User, stack_id: str, limit: int | None = None, offset: int = 0
    ) -> s.StackResponse:
        stack = await self._load_owned_stack(stack_id, user.id)
        page = await self._setting("invoices_rows_page")
        lim = page if limit is None else max(1, min(limit, page))
        off = max(0, offset)
        total = await self._repo.count_rows(stack.id)
        rows = await self._repo.list_rows(stack.id, limit=lim, offset=off)
        return s.StackResponse(
            stack=self._stack_detail(stack, rows, rows_total=total, has_more=off + len(rows) < total)
        )

    async def delete_stack(self, *, user: User, stack_id: str) -> s.RemovedResponse:
        stack = await self._load_owned_stack(stack_id, user.id)
        await self._repo.delete_stack(stack)
        await self._repo.commit()
        return s.RemovedResponse(removed=True)

    # ── batch: validate + count (pre-read, NO charge) ──
    async def validate_batch(
        self, *, user: User, stack_id: str, files: list[UploadFile]
    ) -> s.BatchValidateResponse:
        product = await self._ensure_runnable(user)
        stack = await self._load_owned_stack(stack_id, user.id)
        if not (stack.template or []):
            raise ValidationException(
                "Add a column to this sheet before reading documents.", code="no_columns"
            )
        batch_max = await self._setting("invoices_batch_max_documents")
        if not files:
            raise ValidationException("Add at least one file to read.", code="no_files")
        if len(files) > batch_max:
            raise ValidationException(
                f"You can drop up to {batch_max} documents at a time. Try fewer.", code="batch_over_cap"
            )
        pdf_max_bytes = await self._setting("invoices_pdf_max_bytes")
        image_max_bytes = await self._setting("invoices_image_max_bytes")
        pdf_max_pages = await self._setting("invoices_pdf_max_pages")
        downscale_px = await self._setting("invoices_image_downscale_max_px")

        batch_id = uuid.uuid4()
        accepted: list[s.AcceptedFile] = []
        rejected: list[s.RejectedFile] = []
        for index, file in enumerate(files):
            filename = uploads.safe_filename(file.filename)
            try:
                kind, prepared = await self._verify_and_prepare(
                    file,
                    pdf_max_bytes=pdf_max_bytes,
                    image_max_bytes=image_max_bytes,
                    pdf_max_pages=pdf_max_pages,
                    downscale_px=downscale_px,
                )
            except uploads.UploadError as exc:
                rejected.append(s.RejectedFile(filename=filename, reason=str(exc)))
                continue
            except asyncio.TimeoutError:
                rejected.append(s.RejectedFile(filename=filename, reason="upload_timeout"))
                continue
            await self._repo.add_read(
                InvoiceRead(
                    id=uuid.uuid4(),
                    stack_id=stack.id,
                    user_id=user.id,
                    batch_id=batch_id,
                    filename=filename,
                    kind=kind,
                    status="pending",
                    cost_credits=0,
                    source_bytes=prepared,
                    product_id=product.id,
                    product_slug=INVOICES_TO_SPREADSHEET_SLUG,
                )
            )
            accepted.append(s.AcceptedFile(index=index, filename=filename, kind=kind))

        read_credits = await self._setting("invoices_read_credits")
        if not accepted:
            await self._repo.rollback()  # nothing to persist; nothing charged
            return s.BatchValidateResponse(
                batch_id=str(batch_id), accepted=[], rejected=rejected,
                read_credits=read_credits, will_read_count=0,
            )
        await self._repo.commit()
        return s.BatchValidateResponse(
            batch_id=str(batch_id), accepted=accepted, rejected=rejected,
            read_credits=read_credits, will_read_count=len(accepted),
        )

    async def _verify_and_prepare(
        self,
        file: UploadFile,
        *,
        pdf_max_bytes: int,
        image_max_bytes: int,
        pdf_max_pages: int,
        downscale_px: int,
    ) -> tuple[str, bytes]:
        """Read in bounded chunks, verify the true type by content, and prepare the bytes for the vision
        read (a PDF kept as is within its page cap; a photo downscaled). Raises uploads.UploadError on a
        bad/over-cap/empty/wrong-type file (the caller reports it per-file, pre-charge)."""
        data = await uploads.read_capped(file, max_bytes=image_max_bytes)  # the larger of the two caps
        kind = uploads.detect_vision_kind(data)
        if kind == "pdf":
            if len(data) > pdf_max_bytes:
                raise uploads.UploadError("file_too_large")
            await uploads.verify_pdf(data, max_pages=pdf_max_pages)  # rejects encrypted / over-pages / corrupt
            return "pdf", data
        return "image", await uploads.downscale_image(data, max_px=downscale_px)

    # ── confirm-to-read: charge per document, run in the background ──
    async def read_batch(self, *, user: User, stack_id: str, batch_id: str) -> s.ReadStartResponse:
        await self._ensure_runnable(user)
        stack = await self._load_owned_stack(stack_id, user.id)
        bid = self._parse_uuid(batch_id, "No such batch")
        reads = await self._repo.list_reads_for_batch(stack.id, bid)
        if not reads:
            raise NotFoundException("No such batch")

        pending = [r for r in reads if r.status == "pending"]
        if not pending:
            # already started (an idempotent re-submit): return the current statuses, no second charge
            return s.ReadStartResponse(
                reads=[s.ReadStatus(id=str(r.id), filename=r.filename, status=r.status) for r in reads],
                charged_credits=sum(r.cost_credits for r in reads),
                skipped_for_credits=0,
            )

        price = await self._setting("invoices_read_credits")
        max_tokens = await self._setting("invoices_extract_max_tokens")
        columns = list(stack.template or [])
        if not columns:
            raise ValidationException("Add a column to this sheet first.", code="no_columns")

        charged = 0
        to_run: list[uuid.UUID] = []
        payment_exc: PaymentException | None = None
        for read in pending:
            locked = await self._repo.lock_read(read.id)
            if locked is None or locked.status != "pending":
                continue  # another request already claimed it
            try:
                tx = await self._credits.spend(
                    user.id, credits=price, product_run_id=None,
                    idempotency_key=f"{locked.id.hex}:read:charge",
                    product_slug=INVOICES_TO_SPREADSHEET_SLUG,
                )
            except PaymentException as exc:
                payment_exc = exc  # out of credits / frozen: stop; already-charged reads stand
                break
            locked.credit_transaction_id = tx.id
            locked.cost_credits = price
            locked.status = "running"
            to_run.append(locked.id)
            charged += price
        await self._repo.commit()  # release the wallet + read locks; running + charged is now durable

        if payment_exc is not None and not to_run:
            raise payment_exc  # nothing could be charged -> 402 run gate

        if to_run:
            jobs.spawn(uuid.uuid4(), lambda ids=to_run: _run_batch_reads(ids, columns, max_tokens))

        reads = await self._repo.list_reads_for_batch(stack.id, bid)
        skipped = sum(1 for r in reads if r.status == "pending")
        return s.ReadStartResponse(
            reads=[s.ReadStatus(id=str(r.id), filename=r.filename, status=r.status) for r in reads],
            charged_credits=charged,
            skipped_for_credits=skipped,
        )

    # ── review (polled) ──
    async def get_batch(self, *, user: User, stack_id: str, batch_id: str) -> s.BatchReviewResponse:
        stack = await self._load_owned_stack(stack_id, user.id)
        bid = self._parse_uuid(batch_id, "No such batch")
        reads = await self._repo.list_reads_for_batch(stack.id, bid)
        if not reads:
            raise NotFoundException("No such batch")
        cell_max = await self._setting("invoices_cell_max_chars")
        if any(r.status in ("pending", "running") for r in reads):
            status = "reading"
        elif any(r.status == "succeeded" and r.extracted is None for r in reads):
            status = "discarded"  # discard released the candidates; a succeeded read with no extracted means discarded
        else:
            status = "ready"
        discarded = status == "discarded"
        return s.BatchReviewResponse(
            status=status,
            candidate_columns=[] if discarded else self._candidate_columns(stack),
            rows=[] if discarded else self._review_rows(reads, cell_max),
            charged_credits=sum(r.cost_credits for r in reads),
        )

    async def review_edit(
        self, *, user: User, stack_id: str, batch_id: str, data: s.ReviewEditRequest
    ) -> s.ReviewEditResponse:
        stack = await self._load_owned_stack(stack_id, user.id)
        bid = self._parse_uuid(batch_id, "No such batch")
        reads = await self._repo.list_reads_for_batch(stack.id, bid)
        if not reads:
            raise NotFoundException("No such batch")
        cell_max = await self._setting("invoices_cell_max_chars")
        if data.cells:
            by_id = {str(r.id): r for r in reads}
            touched: set[str] = set()
            for cell in data.cells:
                read = by_id.get(cell.read_id)
                if read is None:
                    continue  # a cell for a read not in this batch is ignored (no enumeration)
                extracted = dict(read.extracted or {})
                rows = [dict(r) for r in (extracted.get("rows") or [])]
                if not 0 <= cell.row_index < len(rows):
                    continue  # a row_index outside this read's rows is ignored
                rows[cell.row_index][cell.key] = sanitize_text(cell.value)[:cell_max]
                extracted["rows"] = rows
                read.extracted = extracted
                touched.add(cell.read_id)
            if touched:
                await self._repo.commit()
        return s.ReviewEditResponse(
            candidate_columns=self._candidate_columns(stack),
            rows=self._review_rows(reads, cell_max),
        )

    # ── confirm: append rows under the stack's fixed columns (free, one tx) ──
    async def confirm(
        self, *, user: User, stack_id: str, batch_id: str
    ) -> s.ConfirmResponse:
        sid = self._parse_uuid(stack_id, "No such stack")
        stack = await self._repo.lock_stack_for_user(sid, user.id)
        if stack is None:
            raise NotFoundException("No such stack")
        bid = self._parse_uuid(batch_id, "No such batch")
        reads = await self._repo.list_reads_for_batch(stack.id, bid)
        if not reads:
            raise NotFoundException("No such batch")
        succeeded = [r for r in reads if r.status == "succeeded"]
        if not succeeded:
            raise ValidationException("There are no rows to confirm.", code="nothing_to_confirm")

        # A discarded batch released its candidates (extracted set to NULL on a succeeded read); never append it.
        if any(r.extracted is None for r in succeeded):
            raise ValidationException(
                "This read was discarded; it was not added to your sheet.", code="batch_discarded"
            )

        # Idempotent confirm: if rows already point at these reads, the batch is confirmed; return as is.
        if await self._repo.count_rows_from_reads([r.id for r in succeeded]) > 0:
            return s.ConfirmResponse(appended=0, stack=self._stack_brief(stack))

        cell_max = await self._setting("invoices_cell_max_chars")
        cols = list(stack.template or [])  # the stack's fixed, owner-defined columns (confirm never changes them)
        if not cols:
            raise ValidationException("Add a column to this sheet first.", code="no_columns")

        candidate_total = sum(len((r.extracted or {}).get("rows") or []) for r in succeeded)
        rows_max = await self._setting("invoices_rows_max")
        if stack.rows_count + candidate_total > rows_max:
            raise ConflictException(
                "This stack is full. Start a fresh stack for the new period.", code="rows_cap"
            )

        start = await self._repo.max_ordinal(stack.id) + 1
        appended = 0
        for read in succeeded:
            for values in (read.extracted or {}).get("rows") or []:
                row_data = {
                    col["key"]: sanitize_text(str((values or {}).get(col["key"], "") or ""))[:cell_max]
                    for col in cols
                }
                await self._repo.add_row(
                    InvoiceRow(
                        id=uuid.uuid4(), stack_id=stack.id, source_read_id=read.id,
                        ordinal=start + appended, data=row_data,
                    )
                )
                appended += 1
        stack.rows_count = stack.rows_count + appended
        for read in reads:
            read.source_bytes = None  # batch confirmed; release the held document bytes
        await self._repo.commit()
        return s.ConfirmResponse(appended=appended, stack=self._stack_brief(stack))

    async def discard(self, *, user: User, stack_id: str, batch_id: str) -> s.DiscardResponse:
        """Decline a batch under review: release its candidate rows + held document bytes so nothing is
        appended. The read records stay as the proof of charge; there is no credit-back and no read row is
        deleted (the drain-protection principle). Idempotent; serializes with confirm on the stack lock."""
        sid = self._parse_uuid(stack_id, "No such stack")
        stack = await self._repo.lock_stack_for_user(sid, user.id)
        if stack is None:
            raise NotFoundException("No such stack")
        bid = self._parse_uuid(batch_id, "No such batch")
        # include_source: the already-released check below READS source_bytes (deferred by default).
        reads = await self._repo.list_reads_for_batch(stack.id, bid, include_source=True)
        if not reads:
            raise NotFoundException("No such batch")
        charged = sum(r.cost_credits for r in reads)
        succeeded = [r for r in reads if r.status == "succeeded"]

        # Already confirmed (rows exist from these reads): the batch was kept, there is nothing to discard.
        if succeeded and await self._repo.count_rows_from_reads([r.id for r in succeeded]) > 0:
            raise ConflictException("This read was already added to your sheet.", code="already_confirmed")

        # Idempotent: an already-released batch (a second discard) is a no-op success.
        if all(r.extracted is None and r.source_bytes is None for r in reads):
            return s.DiscardResponse(discarded=True, charged_credits=charged)

        for read in reads:
            read.extracted = None     # release the candidates (the terminal discarded signal on a succeeded read)
            read.source_bytes = None  # release the held document bytes, exactly as confirm does
        await self._repo.commit()
        return s.DiscardResponse(discarded=True, charged_credits=charged)

    # ── the running sheet (free to use) ──
    async def build_sheet(self, *, user: User, stack_id: str) -> tuple[bytes, str]:
        stack = await self._load_owned_stack(stack_id, user.id)
        rows = await self._repo.list_rows(stack.id)
        data_rows = [{"data": row.data} for row in rows]
        content = await asyncio.to_thread(xlsx.build_xlsx, stack.name, stack.template or [], data_rows)
        return content, xlsx.sheet_filename(stack.name)

    async def email_sheet(self, *, user: User, stack_id: str, to: str) -> s.EmailResponse:
        stack = await self._load_owned_stack(stack_id, user.id)
        await self._enforce_email_cap(user.id)  # a calm 429 over the per-owner daily cap, before any email is built
        rows = await self._repo.list_rows(stack.id)
        data_rows = [{"data": row.data} for row in rows]
        content = await asyncio.to_thread(xlsx.build_xlsx, stack.name, stack.template or [], data_rows)
        recipients = list(
            dict.fromkeys(r for r in (to.strip().lower(), (user.email or "").strip().lower()) if r)
        )
        await emails.send_sheet_email(
            stack_name=stack.name,
            filename=xlsx.sheet_filename(stack.name),
            xlsx=content,
            recipients=recipients,
            row_count=len(rows),
        )
        # Count this send against the per-owner daily cap (~25h TTL); only a delivered send counts.
        await counters.incrby(self._email_counter_key(user.id), 1, ttl_seconds=90_000)
        stack.last_emailed_at = _now()  # the visible "last sent" record (last send only, not a log)
        stack.last_emailed_to = recipients
        await self._repo.commit()
        return s.EmailResponse(
            sent=True, last_emailed=s.LastEmailed(at=stack.last_emailed_at, to=recipients)
        )

    # ── post-save fixes (free): edit a cell, delete a row, undo the last destructive edit ──
    async def edit_row(
        self, *, user: User, stack_id: str, row_id: str, data: dict[str, str]
    ) -> s.RowResponse:
        sid = self._parse_uuid(stack_id, "No such stack")
        stack = await self._repo.lock_stack_for_user(sid, user.id)
        if stack is None:
            raise NotFoundException("No such stack")
        rid = self._parse_uuid(row_id, "No such row")
        row = await self._repo.get_row_for_stack(rid, stack.id)
        if row is None:
            raise NotFoundException("No such row")
        cell_max = await self._setting("invoices_cell_max_chars")
        template_keys = {col.get("key") for col in (stack.template or [])}
        new_data = {
            key: sanitize_text(str(value))[:cell_max]
            for key, value in data.items()
            if key in template_keys
        }
        stack.undo_snapshot = {
            "action": "edit", "row_id": str(row.id), "prior_data": row.data, "ordinal": row.ordinal,
        }
        row.data = new_data
        await self._repo.commit()
        return s.RowResponse(row=s.RowOut(id=str(row.id), ordinal=row.ordinal, data=row.data))

    async def delete_row(self, *, user: User, stack_id: str, row_id: str) -> s.RemovedResponse:
        sid = self._parse_uuid(stack_id, "No such stack")
        stack = await self._repo.lock_stack_for_user(sid, user.id)
        if stack is None:
            raise NotFoundException("No such stack")
        rid = self._parse_uuid(row_id, "No such row")
        row = await self._repo.get_row_for_stack(rid, stack.id)
        if row is None:
            raise NotFoundException("No such row")
        stack.undo_snapshot = {
            "action": "delete", "row_id": str(row.id), "prior_data": row.data, "ordinal": row.ordinal,
        }
        await self._repo.delete_row(row)
        stack.rows_count = max(0, stack.rows_count - 1)
        await self._repo.commit()
        return s.RemovedResponse(removed=True)

    async def undo(self, *, user: User, stack_id: str) -> s.StackResponse:
        sid = self._parse_uuid(stack_id, "No such stack")
        stack = await self._repo.lock_stack_for_user(sid, user.id)
        if stack is None:
            raise NotFoundException("No such stack")
        snapshot = stack.undo_snapshot
        if not snapshot:
            raise ValidationException("There is nothing to undo.", code="nothing_to_undo")
        action = snapshot.get("action")
        if action == "delete":
            try:
                rid = uuid.UUID(str(snapshot.get("row_id")))
            except (ValueError, TypeError):
                rid = uuid.uuid4()
            ordinal = int(snapshot.get("ordinal") or (await self._repo.max_ordinal(stack.id) + 1))
            await self._repo.add_row(
                InvoiceRow(
                    id=rid, stack_id=stack.id, ordinal=ordinal, data=snapshot.get("prior_data") or {}
                )
            )
            stack.rows_count = stack.rows_count + 1
        elif action == "edit":
            try:
                rid = uuid.UUID(str(snapshot.get("row_id")))
            except (ValueError, TypeError):
                rid = None
            row = await self._repo.get_row_for_stack(rid, stack.id) if rid else None
            if row is not None:
                row.data = snapshot.get("prior_data") or {}
        stack.undo_snapshot = None
        await self._repo.commit()
        page = await self._setting("invoices_rows_page")
        total = await self._repo.count_rows(stack.id)
        rows = await self._repo.list_rows(stack.id, limit=page, offset=0)
        return s.StackResponse(
            stack=self._stack_detail(stack, rows, rows_total=total, has_more=len(rows) < total)
        )

    # ── serialization helpers ──
    def _candidate_columns(self, stack: InvoiceStack) -> list[s.ColumnOut]:
        # The review shows EXACTLY the stack's defined columns (the fixed schema). The reads' extracted rows are
        # keyed to these columns; nothing the document carries outside them is captured (the deterministic ledger).
        cols: list[s.ColumnOut] = []
        seen: set[str] = set()
        for col in stack.template or []:
            key = col.get("key")
            if not key or key in seen:
                continue
            seen.add(key)
            cols.append(
                s.ColumnOut(key=key, label=col.get("label") or _humanize(key), type=_coerce_type(col.get("type")))
            )
        return cols

    def _review_rows(self, reads: list[InvoiceRead], cell_max: int) -> list[s.ReviewRow]:
        rows: list[s.ReviewRow] = []
        for read in reads:
            extracted_rows = (read.extracted or {}).get("rows")
            # a failed read still occupies one review line (so the owner sees "could not read this one");
            # a succeeded read contributes one line per extracted row (a statement contributes many).
            if not extracted_rows:
                extracted_rows = [{}]
            for index, values in enumerate(extracted_rows):
                clean = {key: str(value or "")[:cell_max] for key, value in (values or {}).items()}
                rows.append(
                    s.ReviewRow(
                        read_id=str(read.id), row_index=index, filename=read.filename, status=read.status,
                        values=clean, error=(read.error if read.status == "failed" else None),
                    )
                )
        return rows

    def _normalize_columns(self, columns: list[s.ColumnInput], columns_max: int, label_max: int) -> list[dict]:
        """Owner-typed columns -> the stored template. A label is required; the key is the owner's stable key
        (a rename keeps it) or one derived from the label (a new column), made unique within the stack. An
        empty-label column is skipped; the list is capped at columns_max."""
        out: list[dict] = []
        seen: set[str] = set()
        for col in columns:
            label = dedash(sanitize_text(col.label))[:label_max].strip()
            if not label:
                continue
            raw_key = sanitize_text(col.key)[:80].strip() if col.key else ""
            base = raw_key or _slugify(label)
            key = base
            suffix = 2
            while key in seen:
                key = f"{base}_{suffix}"
                suffix += 1
            seen.add(key)
            out.append({"key": key, "label": label, "type": _coerce_type(col.type)})
            if len(out) >= columns_max:
                break
        return out

    def _stack_brief(self, stack: InvoiceStack) -> s.StackBrief:
        return s.StackBrief(
            id=str(stack.id),
            name=stack.name,
            template=[
                s.ColumnOut(key=c["key"], label=c.get("label") or _humanize(c["key"]), type=_coerce_type(c.get("type")))
                for c in (stack.template or [])
                if c.get("key")
            ],
            rows_count=stack.rows_count,
        )

    def _stack_detail(
        self, stack: InvoiceStack, rows: list[InvoiceRow], *, rows_total: int, has_more: bool
    ) -> s.StackDetail:
        return s.StackDetail(
            id=str(stack.id),
            name=stack.name,
            template=[
                s.ColumnOut(key=c["key"], label=c.get("label") or _humanize(c["key"]), type=_coerce_type(c.get("type")))
                for c in (stack.template or [])
                if c.get("key")
            ],
            rows=[s.RowOut(id=str(r.id), ordinal=r.ordinal, data=r.data or {}) for r in rows],
            rows_total=rows_total,
            has_more=has_more,
            last_emailed=self._last_emailed(stack),
        )

    def _last_emailed(self, stack: InvoiceStack) -> s.LastEmailed | None:
        if not stack.last_emailed_at:
            return None
        return s.LastEmailed(at=stack.last_emailed_at, to=list(stack.last_emailed_to or []))

    # ── lookups ──
    def _parse_uuid(self, value: str, not_found: str) -> uuid.UUID:
        try:
            return uuid.UUID(str(value))
        except (ValueError, TypeError):
            raise NotFoundException(not_found)

    async def _load_owned_stack(self, stack_id: str, user_id: uuid.UUID) -> InvoiceStack:
        sid = self._parse_uuid(stack_id, "No such stack")
        stack = await self._repo.get_stack_for_user(sid, user_id)
        if stack is None:
            raise NotFoundException("No such stack")  # cross-user -> 404, no enumeration
        return stack


# ───────────────────────────────────────────────────────────────────
# Background execution (fresh sessions; the request session is gone). NO-AUTO-REFUND on any failure.
# ───────────────────────────────────────────────────────────────────
async def _run_batch_reads(read_ids: list[uuid.UUID], columns: list[dict], max_tokens: int) -> None:
    semaphore = asyncio.Semaphore(_READ_CONCURRENCY)

    async def _one(read_id: uuid.UUID) -> None:
        async with semaphore:
            await asyncio.shield(_run_and_settle(read_id, columns, max_tokens))

    await asyncio.gather(*(_one(rid) for rid in read_ids), return_exceptions=True)


async def _run_and_settle(read_id: uuid.UUID, columns: list[dict], max_tokens: int) -> None:
    """Run one document's vision read on a fresh session, then settle succeeded/failed. NO credit-back."""
    async with async_session_factory() as session:
        read = await session.get(InvoiceRead, read_id)
        if read is None or read.status != "running" or not read.source_bytes:
            return
        kind = read.kind
        source = bytes(read.source_bytes)
        user_id = read.user_id

    status = "failed"
    extracted: dict | None = None
    error: str | None = "read_failed"
    try:
        block = await asyncio.to_thread(uploads.prepare_vision_document, source, kind=kind)
        with use_request_context(user_id=user_id, session_id=read_id):
            state = await asyncio.wait_for(
                invoice_extract_graph.ainvoke(
                    {"content_block": block, "columns": columns, "max_tokens": max_tokens}
                ),
                timeout=_graph_timeout(),
            )
        if state.get("failed"):
            raise RuntimeError(state.get("error") or "read_failed")
        extracted = {
            "rows": [dict(r) for r in (state.get("rows") or [])],
            "labels": state.get("labels") or {},
            "order": state.get("order") or [],
        }
        status, error = "succeeded", None
    except Exception as exc:  # noqa: BLE001 — any failure stays charged (no credit-back); never a guessed row
        logger.warning("invoice read %s failed; charge stands (no credit-back): %s", read_id, exc)

    async with async_session_factory() as session:
        read = await session.get(InvoiceRead, read_id)
        if read is not None:
            read.status = status
            read.extracted = extracted
            read.error = error
            read.completed_at = _now()
        await session.commit()


async def sweep() -> None:
    """Boot recovery (wired in main.lifespan, mirroring the other products). Resolve any read stranded
    running past the cutoff to failed (the charge STANDS, NO credit-back, the 0.97.0 drain-protection
    principle), drop abandoned uncharged uploads, and release held document bytes past the review window."""
    now = _now()
    running_cutoff = now - timedelta(minutes=_STRANDED_RUNNING_MINUTES)
    review_cutoff = now - timedelta(hours=_REVIEW_RETENTION_HOURS)
    async with async_session_factory() as session:
        repo = InvoicesToSpreadsheetRepository(session)
        stranded = await repo.list_stranded_running_reads(older_than=running_cutoff)
        for read in stranded:
            read.status = "failed"
            read.error = "stranded"
            read.completed_at = now
            read.source_bytes = None
        purged = await repo.delete_abandoned_pending_reads(older_than=review_cutoff)
        cleared = await repo.clear_old_source_bytes(older_than=review_cutoff)
        await session.flush()
        await session.commit()
        if stranded or purged or cleared:
            logger.info(
                "Invoices boot sweep: failed %d stranded read(s) (charge stands), purged %d abandoned "
                "upload(s), cleared %d held document(s)",
                len(stranded), purged, cleared,
            )
