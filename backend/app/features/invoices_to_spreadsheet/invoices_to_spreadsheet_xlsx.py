"""Build a stack's running sheet as a typed, byte-stable XLSX (the one download format, no CSV).

One rule made concrete: the product owns the spreadsheet structure end to end, so a confirmed value
survives the round trip. Cells are written with EXPLICIT types from the column template: a text column
(invoice numbers, any leading-zero identifier) is written as text so Excel never reformats it; a
number/currency column becomes a real number; a date column becomes a real date. A value that cannot be
parsed for its declared type falls back to text rather than being mangled (never corrupt a confirmed value).

Deterministic + byte-stable for the same data: the workbook's timestamps are pinned and the output zip is
re-packed with fixed entry times, so a re-download of an unchanged stack is byte-identical (the SPEC
guarantee), built lazily so the app boots without openpyxl.
"""

from __future__ import annotations

import io
import re
import zipfile
from datetime import date, datetime

_FIXED_DT = datetime(2020, 1, 1, 0, 0, 0)         # pinned workbook created/modified, for byte-stability
_FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)           # pinned zip entry time, for byte-stability
_CURRENCY_FORMAT = "#,##0.00"
_NUMBER_FORMAT = "0.######"
_DATE_FORMAT = "yyyy-mm-dd"
_TEXT_FORMAT = "@"

_DATE_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d",
    "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d/%m/%y", "%d.%m.%y",
)


def _to_number(raw: str) -> float | None:
    """Best-effort parse of an invoice amount to a number, tolerant of currency symbols + either separator
    convention. Returns None when it cannot parse confidently (the caller then keeps the value as text)."""
    s = (raw or "").strip()
    if not s:
        return None
    negative = s.startswith("(") and s.endswith(")")  # accounting-style negatives
    t = re.sub(r"[^\d.,\-]", "", s)
    if not re.search(r"\d", t):
        return None
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):       # comma is the decimal separator (1.500,00)
            t = t.replace(".", "").replace(",", ".")
        else:                                  # dot is the decimal separator (1,500.00)
            t = t.replace(",", "")
    elif "," in t:
        parts = t.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):  # one comma, 1-2 trailing digits -> decimal
            t = t.replace(",", ".")
        else:                                            # thousands separators
            t = t.replace(",", "")
    try:
        value = float(t)
    except ValueError:
        return None
    return -value if negative else value


def _to_date(raw: str) -> date | None:
    """Best-effort parse of a printed date; international d/m/Y is tried before US m/d/Y. None if unsure."""
    s = (raw or "").strip()
    if not s:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _write_typed(cell, raw: str, column_type: str) -> None:
    if column_type in ("number", "currency"):
        number = _to_number(raw)
        if number is not None:
            cell.value = number
            cell.number_format = _CURRENCY_FORMAT if column_type == "currency" else _NUMBER_FORMAT
            return
    elif column_type == "date":
        parsed = _to_date(raw)
        if parsed is not None:
            cell.value = parsed
            cell.number_format = _DATE_FORMAT
            return
    # text, or a value that did not parse for its declared type: keep it exactly, never reformatted.
    cell.value = raw
    cell.number_format = _TEXT_FORMAT


def _safe_sheet_title(name: str) -> str:
    title = re.sub(r"[\[\]:*?/\\]", " ", name or "Sheet").strip()[:31]
    return title or "Sheet"


def _normalize_zip(raw: bytes) -> bytes:
    """Re-pack the xlsx zip with sorted entries + fixed timestamps so identical data yields identical bytes."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw), "r") as src:
        names = sorted(src.namelist())
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
            for name in names:
                info = zipfile.ZipInfo(filename=name, date_time=_FIXED_ZIP_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o600 << 16
                dst.writestr(info, src.read(name))
    return out.getvalue()


def build_xlsx(stack_name: str, template: list[dict], rows: list[dict]) -> bytes:
    """A workbook from the stack template (header + column types) and its rows; deterministic bytes."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    wb.properties.creator = "Agorem"
    wb.properties.lastModifiedBy = "Agorem"
    wb.properties.created = _FIXED_DT
    wb.properties.modified = _FIXED_DT
    ws = wb.active
    ws.title = _safe_sheet_title(stack_name)

    columns = template or []
    header_font = Font(bold=True)
    for col_index, column in enumerate(columns, start=1):
        header = ws.cell(row=1, column=col_index, value=str(column.get("label") or column.get("key") or ""))
        header.font = header_font

    for row_index, row in enumerate(rows, start=2):
        data = row.get("data") or {}
        for col_index, column in enumerate(columns, start=1):
            key = column.get("key")
            column_type = column.get("type") or "text"
            value = str(data.get(key, "") or "")
            _write_typed(ws.cell(row=row_index, column=col_index), value, column_type)

    buffer = io.BytesIO()
    wb.save(buffer)
    return _normalize_zip(buffer.getvalue())


def sheet_filename(stack_name: str) -> str:
    """A clean .xlsx filename from the stack name (path/control chars stripped)."""
    base = re.sub(r"[\x00-\x1f/\\]", " ", stack_name or "sheet").strip()
    base = re.sub(r"\s+", " ", base)[:80].strip() or "sheet"
    return f"{base}.xlsx"
