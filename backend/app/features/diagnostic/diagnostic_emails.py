"""Diagnostic emails on the branded shell: the assessment to the visitor + a summary to the operator.

The report email renders `report_md` with a tiny, safe markdown converter (HTML is escaped first, so agent
text can never inject markup). The operator summary is operator chrome; the report and the business
picture appear verbatim.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any

from app.core import email_layout as el
from app.core.email import send_email

_SERIF = "'Cormorant Garamond',Georgia,'Times New Roman',serif"


def _md_to_html(md: str) -> str:
    """Escape, then convert a small markdown subset (headings, paragraphs, bold) to safe brand HTML."""
    blocks = re.split(r"\n\s*\n", (md or "").strip())
    parts: list[str] = []
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        if block.startswith("#"):
            text = html.escape(block.lstrip("#").strip())
            parts.append(
                f'<h2 style="font-family:{_SERIF};font-size:20px;font-weight:600;color:{el.INK};margin:22px 0 8px;">{text}</h2>'
            )
        else:
            esc = html.escape(block).replace("\n", "<br>")
            esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
            parts.append(f'<p style="margin:0 0 14px;color:{el.INK};">{esc}</p>')
    return "".join(parts)


_REPORT_SUBJECT = "Diagnostic Results"
_REPORT_TITLE = "Diagnostic Results"


def _preheader(report_md: str) -> str:
    """The inbox preview is the report's own first line (the count, or the no-fit opening sentence), so the
    preview leads with the answer instead of a generic frame."""
    for line in (report_md or "").splitlines():
        text = re.sub(r"\*\*(.+?)\*\*", r"\1", line.strip().lstrip("#").strip())
        if text:
            sentence = text.split(". ")[0]
            return sentence if sentence.endswith(".") else f"{sentence}."
    return _REPORT_SUBJECT


async def send_report_email(*, to: str, report_md: str) -> None:
    body = (
        el.heading(_REPORT_TITLE)
        + '<div style="height:1px;background:rgba(28,24,19,0.10);margin:8px 0 20px;"></div>'
        + _md_to_html(report_md)
    )
    await send_email(to=to, subject=_REPORT_SUBJECT, html=el.shell(body, preheader=_preheader(report_md)))


def _picture_html(shared_memory: dict[str, Any]) -> str:
    topics = (shared_memory or {}).get("topics") or {}
    if not topics:
        return f'<p style="color:{el.MUTED};">No business picture captured.</p>'
    rows = "".join(
        f'<p style="margin:0 0 10px;color:{el.INK};"><strong>{html.escape(str(k))}:</strong> {html.escape(str(v))}</p>'
        for k, v in topics.items()
    )
    notes = (shared_memory or {}).get("notes")
    if notes:
        rows += f'<p style="margin:10px 0 0;color:{el.INK};"><strong>notes:</strong> {html.escape(str(notes))}</p>'
    return rows


def _op_h3(text: str) -> str:
    return f'<h3 style="font-family:{_SERIF};font-size:18px;font-weight:600;color:{el.INK};margin:24px 0 8px;">{html.escape(text)}</h3>'


async def send_operator_summary(
    *,
    to: str,
    session_id: str,
    matched: list[str],
    email: str | None,
    shared_memory: dict[str, Any],
    report_md: str,
    wish_box: str | None,
) -> None:
    """Email Stiliyan an internal summary of a new lead: business, matched products, verified email, wish."""
    headline = ", ".join(matched) if matched else "No match"
    wish = html.escape(wish_box) if wish_box else "(none)"
    raw_memory = html.escape(json.dumps(shared_memory or {}, ensure_ascii=False, indent=2))
    body = (
        el.heading(f"New diagnostic: {html.escape(headline)}")
        + f'<p style="color:{el.MUTED};font-size:13px;margin:0 0 14px;">session {html.escape(session_id)}</p>'
        + f'<p style="margin:0 0 8px;color:{el.INK};"><strong>Matched products:</strong> {html.escape(headline)}</p>'
        + f'<p style="margin:0 0 8px;color:{el.INK};"><strong>Verified email:</strong> {html.escape(email or "(none)")}</p>'
        + f'<p style="margin:0 0 8px;color:{el.INK};"><strong>Wish box:</strong> {wish}</p>'
        + _op_h3("Business picture")
        + _picture_html(shared_memory)
        + _op_h3("The report sent to the visitor")
        + _md_to_html(report_md)
        + _op_h3("Raw shared memory")
        + f'<pre style="white-space:pre-wrap;font-size:12px;background:{el.SAND};padding:12px;border-radius:8px;color:{el.INK};">{raw_memory}</pre>'
    )
    await send_email(to=to, subject=f"New diagnostic: {headline}", html=el.shell(body))


async def send_flagged_alert(*, to: str, session_id: str) -> None:
    """A content-free operator alert that a diagnostic was flagged as possibly illegal (never echoes it).

    The flagged content is kept for review (not deleted); it is just not in this email. The dashboard
    surfaces the session under Leads with a flagged marker, openable by this reference, so the operator
    can read it there."""
    body = (
        el.heading("Diagnostic flagged for review")
        + el.paragraph(
            "A diagnostic was flagged by the moderation screen as possibly illegal or abusive. Its content is "
            "not in this email. It is kept for your review in the operator dashboard, under Leads, where it "
            "is marked as flagged."
        )
        + el.paragraph(f"Session reference: {html.escape(session_id)}.")
    )
    await send_email(to=to, subject="Diagnostic flagged for review", html=el.shell(body))
