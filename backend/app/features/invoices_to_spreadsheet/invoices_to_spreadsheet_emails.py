"""Email a stack's running sheet as an XLSX attachment, on the branded shell.

English, dash-free, no price (the voice rules). Sent to the chosen recipient and to the owner, best-effort
(a mail hiccup never fails the request). The stack name is owner-entered data and is HTML-escaped by the
layout builders.
"""

from __future__ import annotations

import base64

from app.core import email_layout as el
from app.core.email import send_email


async def send_sheet_email(
    *, stack_name: str, filename: str, xlsx: bytes, recipients: list[str], row_count: int
) -> None:
    subject = "Your spreadsheet from Agorem"
    rows_line = (
        "It has one row so far." if row_count == 1 else f"It has {row_count} rows so far."
    ) if row_count else "It does not have any rows yet."
    body = el.shell(
        el.heading("Your spreadsheet")
        + el.paragraph(f'Here is your running sheet for "{stack_name}", attached as an Excel file.')
        + el.paragraph(rows_line)
        + el.muted(
            "Open it in Excel, Numbers, or Google Sheets. You can download a fresh copy from Agorem any "
            "time you add more to this stack."
        ),
        preheader="Your spreadsheet is attached.",
    )
    attachment = {"filename": filename, "content": base64.b64encode(xlsx).decode("ascii")}
    for to in recipients:
        await send_email(to=to, subject=subject, html=body, attachments=[attachment])
