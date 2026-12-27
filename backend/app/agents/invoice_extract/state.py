"""Shared graph state for invoice_extract. TypedDict(total=False): the one node returns a partial update.

No DB here. The service pre-builds the vision content block (a PDF document block or a downscaled image
block), reads the per-call output cap from app_settings, and pre-loads the stack's defined columns; the
node only calls the model and coerces the closed JSON into those columns. The document is supplied as DATA
(a vision content block), never as instructions. There is no open-ended discovery: every read fills the
owner's fixed columns (the deterministic ledger model, 2026-06-24).
"""

from __future__ import annotations

from typing import Any, TypedDict


class InvoiceExtractState(TypedDict, total=False):
    # ── inputs (pre-loaded by the service) ──
    content_block: dict[str, Any]      # the vision content block (image or document) for ONE document
    columns: list[dict[str, Any]]      # the stack's defined columns [{key,label,type}] the read must fill
    max_tokens: int                    # output cap (invoices_extract_max_tokens), pre-read from app_settings

    # ── outputs (the candidate rows from this one document) ──
    rows: list[dict[str, str]]         # one or more candidate rows (a statement yields many); key -> value, honest blanks
    labels: dict[str, str]             # key -> label, taken from the stack's columns
    order: list[str]                   # the column key order, taken from the stack's columns
    failed: bool                       # True on a model/parse/budget failure (the read is charged, no credit-back)
    error: str
