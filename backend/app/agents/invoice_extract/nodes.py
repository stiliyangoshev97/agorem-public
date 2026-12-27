"""Pure async LangGraph node for invoice_extract. No DB; the service pre-loads the document block + columns.

One node reads ONE document with Claude's own vision (temperature 0, via claude_client.guarded_call) and
coerces the model's closed JSON into candidate rows keyed to the stack's defined columns, with honest blanks.
There is ONE read mode: fill the owner's fixed columns (the deterministic ledger, 2026-06-24). There is no
open-ended broad pass and no add-field re-read; a field the document carries outside the defined columns is
not captured. Any model, parse, or budget failure returns a `failed` sentinel; the service marks that read
`failed` and KEEPS THE CHARGE (the 0.97.0 drain-protection principle, no credit-back), never a guessed row.
The grounding guarantee is the low temperature + the fixed schema + the report-what-is-on-the-page stance +
the closed output + the mandatory human confirm (an invoice value lives on the image, so there is no
document text to substring-verify as in the contract reader); the review screen is the safety net.
"""

from __future__ import annotations

import json
import logging
import re

from app.agents.invoice_extract import prompts
from app.agents.invoice_extract.state import InvoiceExtractState
from app.config import get_settings
from app.core.claude_client import LLMBudgetExceeded, guarded_call
from app.core.sanitize import sanitize_text

logger = logging.getLogger(__name__)

FEATURE = "invoices_to_spreadsheet"
_DEFAULT_MAX_TOKENS = 6000  # fits a multi-row statement's columnar JSON; the service passes the app_settings value
_VALUE_MAX = 1000     # node safety cap; the service truncates to invoices_cell_max_chars on persist
_TURN_TIMEOUT = 90.0
_SUBSCRIPTION_TURN_TIMEOUT = 240.0  # subscription mode (local dev) runs the non-streaming CLI; give it room


def _turn_timeout() -> float:
    return _SUBSCRIPTION_TURN_TIMEOUT if get_settings().claude_auth_mode == "subscription" else _TURN_TIMEOUT


def _parse_json(text: str) -> dict | None:
    if not text:
        return None
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n?", "", t)
        t = re.sub(r"\n?```$", "", t).strip()
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end == -1 or end < start:
        return None
    try:
        parsed = json.loads(t[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _clean_value(text: str) -> str:
    """A cell value: the document's own data. Sanitised (HTML/control stripped, NFC) but NEVER de-dashed,
    since an invoice number or amount may legitimately contain a hyphen; capped at a node safety limit."""
    return sanitize_text(text)[:_VALUE_MAX]


def _cell(raw: list, index: int) -> str:
    """One value from a row array, blank past the end or for a null (alignment is preserved by position)."""
    return _clean_value(str(raw[index])) if index < len(raw) and raw[index] is not None else ""


def _coerce_template(data: dict, columns: list[dict]) -> dict:
    """Coerce the closed JSON into rows keyed to the stack's defined columns. Primary: array rows aligned to
    the column order. Fallbacks: object rows keyed by column key, or a legacy single `{"values":{...}}`. A
    field the document carried outside the defined columns is dropped (the fixed schema)."""
    keys = [str(col.get("key")) for col in columns if col.get("key")]
    labels = {str(col.get("key")): str(col.get("label") or col.get("key")) for col in columns if col.get("key")}
    raw_rows = data.get("rows")
    if not isinstance(raw_rows, list):
        raw_rows = [data["values"]] if isinstance(data.get("values"), dict) else []
    rows: list[dict[str, str]] = []
    for raw in raw_rows:
        if isinstance(raw, list):
            rows.append({key: _cell(raw, i) for i, key in enumerate(keys)})
        elif isinstance(raw, dict):
            rows.append({key: _clean_value(str(raw.get(key) or "")) for key in keys})
    return {"rows": rows, "labels": labels, "order": list(keys), "failed": False}


async def extract(state: InvoiceExtractState) -> dict:
    """Read one document into the stack's defined columns and return its candidate rows (or a `failed`)."""
    block = state.get("content_block")
    if not block:
        return {"failed": True, "error": "no_document"}
    columns = state.get("columns") or []
    if not columns:
        return {"failed": True, "error": "no_columns"}
    max_tokens = int(state.get("max_tokens") or _DEFAULT_MAX_TOKENS)

    system, user = prompts.template_system(columns), prompts.template_user(columns)
    try:
        completion = await guarded_call(
            system=system,
            user_text=user,
            content_blocks=[block],
            model=get_settings().invoices_vision_model,
            max_tokens=max_tokens,
            temperature=0,  # the same document yields the same fields on every run (fixed schema)
            timeout=_turn_timeout(),
            feature=FEATURE,
            call_site="extract",
        )
    except LLMBudgetExceeded:
        return {"failed": True, "error": "budget"}
    except Exception as exc:  # noqa: BLE001 — any model/transport failure is a system failure (charged, no row)
        logger.warning("invoice_extract read failed: %s", exc)
        return {"failed": True, "error": "read_failed"}

    data = _parse_json(completion.text)
    if data is None:
        return {"failed": True, "error": "unparseable"}
    return _coerce_template(data, columns)
