"""Invoices to Spreadsheet endpoints (signed-in owner; slug path 'invoices-to-spreadsheet').

The only charge point is a document READ; Turnstile is verified BEFORE any LLM call on the read + add-field
routes. All reads/writes are ownership-scoped (cross-user -> 404). Route ordering: the static `/stacks`
collection paths are declared before the `/{stack_id}` variants, and each `/{stack_id}` sub-resource has a
static suffix (`/batches`, `/rows`, `/undo`, `/sheet.xlsx`, `/email`) so a collection or action is never
captured as an id.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile

from app.core.dependencies import get_current_user
from app.core.maintenance import require_app_available
from app.core.rate_limit import (
    RATE_LIMIT_DEFAULT,
    RATE_LIMIT_INVOICES_READ,
    limiter,
)
from app.core.turnstile import verify_turnstile
from app.db.models.user import User
from app.features.invoices_to_spreadsheet import invoices_to_spreadsheet_schemas as s
from app.features.invoices_to_spreadsheet.invoices_to_spreadsheet_controller import (
    InvoicesToSpreadsheetController,
)
from app.features.invoices_to_spreadsheet.invoices_to_spreadsheet_dependencies import (
    get_invoices_to_spreadsheet_controller,
)

router = APIRouter(prefix="/api/invoices-to-spreadsheet", tags=["invoices-to-spreadsheet"])

_TURNSTILE_ACTION = "invoices_read"
_XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _remote_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ── stacks (collection) ──
@router.get("/stacks", response_model=s.StackListResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def list_stacks(
    request: Request,
    user: User = Depends(get_current_user),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.StackListResponse:
    return await controller.list_stacks(user=user)


@router.post("/stacks", response_model=s.StackBriefResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def create_stack(
    request: Request,
    data: s.CreateStackRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.StackBriefResponse:
    return await controller.create_stack(user=user, data=data)


# ── a single stack (the running sheet) ──
@router.get("/stacks/{stack_id}", response_model=s.StackResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_stack(
    request: Request,
    stack_id: str,
    limit: int | None = Query(default=None, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.StackResponse:
    return await controller.get_stack(user=user, stack_id=stack_id, limit=limit, offset=offset)


@router.patch("/stacks/{stack_id}", response_model=s.StackBriefResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def rename_stack(
    request: Request,
    stack_id: str,
    data: s.RenameStackRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.StackBriefResponse:
    return await controller.rename_stack(user=user, stack_id=stack_id, data=data)


@router.patch("/stacks/{stack_id}/columns", response_model=s.StackBriefResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def edit_columns(
    request: Request,
    stack_id: str,
    data: s.EditColumnsRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.StackBriefResponse:
    return await controller.edit_columns(user=user, stack_id=stack_id, data=data)


@router.delete("/stacks/{stack_id}", response_model=s.RemovedResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def delete_stack(
    request: Request,
    stack_id: str,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.RemovedResponse:
    return await controller.delete_stack(user=user, stack_id=stack_id)


# ── batch: validate + count (no charge) -> confirm-to-read (charge) -> review -> confirm ──
@router.post("/stacks/{stack_id}/batches", response_model=s.BatchValidateResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def validate_batch(
    request: Request,
    stack_id: str,
    files: list[UploadFile] = File(...),
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.BatchValidateResponse:
    return await controller.validate_batch(user=user, stack_id=stack_id, files=files)


@router.post("/stacks/{stack_id}/batches/{batch_id}/read", response_model=s.ReadStartResponse)
@limiter.limit(RATE_LIMIT_INVOICES_READ)
async def read_batch(
    request: Request,
    stack_id: str,
    batch_id: str,
    data: s.ReadBatchRequest | None = None,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.ReadStartResponse:
    token = data.turnstile_token if data else None
    await verify_turnstile(token, action=_TURNSTILE_ACTION, remoteip=_remote_ip(request))
    return await controller.read_batch(user=user, stack_id=stack_id, batch_id=batch_id)


@router.get("/stacks/{stack_id}/batches/{batch_id}", response_model=s.BatchReviewResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_batch(
    request: Request,
    stack_id: str,
    batch_id: str,
    user: User = Depends(get_current_user),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.BatchReviewResponse:
    return await controller.get_batch(user=user, stack_id=stack_id, batch_id=batch_id)


@router.patch("/stacks/{stack_id}/batches/{batch_id}", response_model=s.ReviewEditResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def review_edit(
    request: Request,
    stack_id: str,
    batch_id: str,
    data: s.ReviewEditRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.ReviewEditResponse:
    return await controller.review_edit(user=user, stack_id=stack_id, batch_id=batch_id, data=data)


@router.post("/stacks/{stack_id}/batches/{batch_id}/confirm", response_model=s.ConfirmResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def confirm_batch(
    request: Request,
    stack_id: str,
    batch_id: str,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.ConfirmResponse:
    return await controller.confirm(user=user, stack_id=stack_id, batch_id=batch_id)


@router.post("/stacks/{stack_id}/batches/{batch_id}/discard", response_model=s.DiscardResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def discard_batch(
    request: Request,
    stack_id: str,
    batch_id: str,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.DiscardResponse:
    return await controller.discard(user=user, stack_id=stack_id, batch_id=batch_id)


# ── post-save fixes (free) ──
@router.patch("/stacks/{stack_id}/rows/{row_id}", response_model=s.RowResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def edit_row(
    request: Request,
    stack_id: str,
    row_id: str,
    data: s.RowEditRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.RowResponse:
    return await controller.edit_row(user=user, stack_id=stack_id, row_id=row_id, data=data)


@router.delete("/stacks/{stack_id}/rows/{row_id}", response_model=s.RemovedResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def delete_row(
    request: Request,
    stack_id: str,
    row_id: str,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.RemovedResponse:
    return await controller.delete_row(user=user, stack_id=stack_id, row_id=row_id)


@router.post("/stacks/{stack_id}/undo", response_model=s.StackResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def undo(
    request: Request,
    stack_id: str,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.StackResponse:
    return await controller.undo(user=user, stack_id=stack_id)


# ── the running sheet: download (one XLSX button) + email ──
@router.get("/stacks/{stack_id}/sheet.xlsx", response_class=Response)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def download_sheet(
    request: Request,
    stack_id: str,
    user: User = Depends(get_current_user),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> Response:
    content, filename = await controller.build_sheet(user=user, stack_id=stack_id)
    safe = filename.replace('"', "")
    return Response(
        content=content,
        media_type=_XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{safe}"'},
    )


@router.post("/stacks/{stack_id}/email", response_model=s.EmailResponse)
@limiter.limit(RATE_LIMIT_DEFAULT)  # per-minute backstop; the per-owner daily cap (invoices_email_daily_max) is enforced in the service
async def email_sheet(
    request: Request,
    stack_id: str,
    data: s.EmailRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_app_available),
    controller: InvoicesToSpreadsheetController = Depends(get_invoices_to_spreadsheet_controller),
) -> s.EmailResponse:
    return await controller.email_sheet(user=user, stack_id=stack_id, data=data)
