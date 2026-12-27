"""HTTP mapping for Invoices to Spreadsheet: drive the service, shape responses. No business logic here.

The service raises the typed AppExceptions (402 insufficient/frozen credits, 404 cross-user/unknown, 409
cap/lifecycle, 422 bad input/upload), which the global handler maps to clean JSON.
"""

from __future__ import annotations

from fastapi import UploadFile

from app.db.models.user import User
from app.features.invoices_to_spreadsheet import invoices_to_spreadsheet_schemas as s
from app.features.invoices_to_spreadsheet.invoices_to_spreadsheet_service import (
    InvoicesToSpreadsheetService,
)


class InvoicesToSpreadsheetController:
    def __init__(self, service: InvoicesToSpreadsheetService) -> None:
        self._service = service

    # ── stacks ──
    async def list_stacks(self, *, user: User) -> s.StackListResponse:
        return await self._service.list_stacks(user=user)

    async def create_stack(self, *, user: User, data: s.CreateStackRequest) -> s.StackBriefResponse:
        return await self._service.create_stack(user=user, name=data.name, columns=data.columns)

    async def get_stack(
        self, *, user: User, stack_id: str, limit: int | None = None, offset: int = 0
    ) -> s.StackResponse:
        return await self._service.get_stack(user=user, stack_id=stack_id, limit=limit, offset=offset)

    async def rename_stack(self, *, user: User, stack_id: str, data: s.RenameStackRequest) -> s.StackBriefResponse:
        return await self._service.rename_stack(user=user, stack_id=stack_id, name=data.name)

    async def edit_columns(
        self, *, user: User, stack_id: str, data: s.EditColumnsRequest
    ) -> s.StackBriefResponse:
        return await self._service.edit_columns(user=user, stack_id=stack_id, columns=data.columns)

    async def delete_stack(self, *, user: User, stack_id: str) -> s.RemovedResponse:
        return await self._service.delete_stack(user=user, stack_id=stack_id)

    # ── batch ──
    async def validate_batch(
        self, *, user: User, stack_id: str, files: list[UploadFile]
    ) -> s.BatchValidateResponse:
        return await self._service.validate_batch(user=user, stack_id=stack_id, files=files)

    async def read_batch(self, *, user: User, stack_id: str, batch_id: str) -> s.ReadStartResponse:
        return await self._service.read_batch(user=user, stack_id=stack_id, batch_id=batch_id)

    async def get_batch(self, *, user: User, stack_id: str, batch_id: str) -> s.BatchReviewResponse:
        return await self._service.get_batch(user=user, stack_id=stack_id, batch_id=batch_id)

    async def review_edit(
        self, *, user: User, stack_id: str, batch_id: str, data: s.ReviewEditRequest
    ) -> s.ReviewEditResponse:
        return await self._service.review_edit(user=user, stack_id=stack_id, batch_id=batch_id, data=data)

    async def confirm(self, *, user: User, stack_id: str, batch_id: str) -> s.ConfirmResponse:
        return await self._service.confirm(user=user, stack_id=stack_id, batch_id=batch_id)

    async def discard(self, *, user: User, stack_id: str, batch_id: str) -> s.DiscardResponse:
        return await self._service.discard(user=user, stack_id=stack_id, batch_id=batch_id)

    # ── rows + sheet ──
    async def edit_row(
        self, *, user: User, stack_id: str, row_id: str, data: s.RowEditRequest
    ) -> s.RowResponse:
        return await self._service.edit_row(user=user, stack_id=stack_id, row_id=row_id, data=dict(data.data))

    async def delete_row(self, *, user: User, stack_id: str, row_id: str) -> s.RemovedResponse:
        return await self._service.delete_row(user=user, stack_id=stack_id, row_id=row_id)

    async def undo(self, *, user: User, stack_id: str) -> s.StackResponse:
        return await self._service.undo(user=user, stack_id=stack_id)

    async def build_sheet(self, *, user: User, stack_id: str) -> tuple[bytes, str]:
        return await self._service.build_sheet(user=user, stack_id=stack_id)

    async def email_sheet(self, *, user: User, stack_id: str, data: s.EmailRequest) -> s.EmailResponse:
        return await self._service.email_sheet(user=user, stack_id=stack_id, to=str(data.to))
