"""Pydantic v2 request/response models for Invoices to Spreadsheet (every field capped; extra forbidden).

The owner-entered fields (stack name, column labels, cell values) carry generous string caps here; the
operator-tunable business caps (invoices_stack_name_max_chars, invoices_column_label_max_chars,
invoices_cell_max_chars, the column count, the batch size) are enforced in the service against app_settings.
A cell value is the document's own data, stored verbatim (sanitised, never voice-gated); a column label is
short plain English (sanitised + de-dashed in the service). The slug, lifecycle, and per-document charge
live server-side; the client never sends a price.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

StackName = Annotated[str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)]
ColumnLabel = Annotated[str, StringConstraints(min_length=1, max_length=200, strip_whitespace=True)]
ColumnKey = Annotated[str, StringConstraints(min_length=1, max_length=80, strip_whitespace=True)]
CellValue = Annotated[str, StringConstraints(max_length=2000)]
ColumnType = Literal["text", "number", "date", "currency"]
TurnstileToken = Annotated[str, StringConstraints(max_length=4096)]


# ── columns ──
class ColumnInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: ColumnKey | None = None  # stable column key; the server derives one from the label when absent (a new column)
    label: ColumnLabel
    type: ColumnType = "text"


class ColumnOut(BaseModel):
    key: str
    label: str
    type: ColumnType = "text"


# ── requests ──
class CreateStackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: StackName
    columns: list[ColumnInput] = Field(min_length=1, max_length=60)  # the owner's typed columns; the schema is fixed at creation


class RenameStackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: StackName


class EditColumnsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    columns: list[ColumnInput] = Field(min_length=1, max_length=60)  # add/rename/remove; free, no read


class ReadBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turnstile_token: TurnstileToken | None = None


class CellEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    read_id: str = Field(max_length=64)
    row_index: int = Field(ge=0, le=100000)  # which row within the read (a read may hold several rows)
    key: ColumnKey
    value: CellValue = ""


class ReviewEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cells: list[CellEdit] | None = Field(default=None, max_length=2000)  # correct values only; columns are the stack's fixed schema


class RowEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: dict[str, CellValue] = Field(max_length=60)


class EmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to: EmailStr


# ── responses ──
class StackCaps(BaseModel):
    batch_max_documents: int
    stacks_max: int
    rows_max: int
    columns_max: int
    pdf_max_bytes: int
    image_max_bytes: int


class StackCosts(BaseModel):
    read_credits: int  # per document read; display-only (the charge is server-side, allowance-first)


class StackSummary(BaseModel):
    id: str
    name: str
    columns_count: int
    rows_count: int
    updated_at: datetime


class StackListResponse(BaseModel):
    stacks: list[StackSummary]
    caps: StackCaps
    costs: StackCosts


class RowOut(BaseModel):
    id: str
    ordinal: int
    data: dict[str, str]


class LastEmailed(BaseModel):
    at: datetime
    to: list[str]


class StackDetail(BaseModel):
    id: str
    name: str
    template: list[ColumnOut]
    rows: list[RowOut]
    rows_total: int = 0  # the stack's full row count (the on-screen list is paged)
    has_more: bool = False  # more rows beyond this page
    last_emailed: LastEmailed | None = None  # the last send only (when + to whom), null until first send


class StackResponse(BaseModel):
    stack: StackDetail


class StackBrief(BaseModel):
    id: str
    name: str
    template: list[ColumnOut]
    rows_count: int


class StackBriefResponse(BaseModel):
    stack: StackBrief


# ── batch (validate -> read -> review -> confirm) ──
class AcceptedFile(BaseModel):
    index: int
    filename: str
    kind: Literal["pdf", "image"]


class RejectedFile(BaseModel):
    filename: str
    reason: str


class BatchValidateResponse(BaseModel):
    batch_id: str
    accepted: list[AcceptedFile]
    rejected: list[RejectedFile]
    read_credits: int
    will_read_count: int


class ReadStatus(BaseModel):
    id: str
    filename: str | None = None
    status: Literal["pending", "running", "succeeded", "failed"]


class ReadStartResponse(BaseModel):
    reads: list[ReadStatus]
    charged_credits: int
    skipped_for_credits: int = 0


class ReviewRow(BaseModel):
    read_id: str = Field(max_length=64)
    row_index: int = 0  # the row's position within its read (one read can contribute several rows)
    filename: str | None = None
    status: Literal["pending", "running", "succeeded", "failed"]
    values: dict[str, str]
    error: str | None = None


class BatchReviewResponse(BaseModel):
    status: Literal["reading", "ready", "discarded"]
    candidate_columns: list[ColumnOut]
    rows: list[ReviewRow]
    charged_credits: int


class ReviewEditResponse(BaseModel):
    candidate_columns: list[ColumnOut]
    rows: list[ReviewRow]


class ConfirmResponse(BaseModel):
    appended: int
    stack: StackBrief


class DiscardResponse(BaseModel):
    discarded: bool
    charged_credits: int


class RowResponse(BaseModel):
    row: RowOut


class RemovedResponse(BaseModel):
    removed: bool


class EmailResponse(BaseModel):
    sent: bool
    last_emailed: LastEmailed | None = None
