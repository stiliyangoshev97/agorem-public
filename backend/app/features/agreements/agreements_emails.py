"""Agreement emails on the branded shell: the sign link + executed copy to the client, and operator notices.

The executed copy carries the signed PDF as an attachment when it rendered. Calm, no-hype voice, dash-free.
"""

from __future__ import annotations

import base64
import html as _html

from app.core import email_layout as el
from app.core.email import send_email


def _attachment(pdf_bytes: bytes | None, filename: str) -> list[dict] | None:
    if not pdf_bytes:
        return None
    return [{"filename": filename, "content": base64.b64encode(pdf_bytes).decode()}]


def _attachments(pdf_bytes: bytes | None, certificate_pdf_bytes: bytes | None = None) -> list[dict] | None:
    """The signed document plus, for the upload path, the companion Signature record certificate (0.97.0).
    Either may be missing (a render hiccup); returns None when there is nothing to attach."""
    items: list[dict] = []
    items += _attachment(pdf_bytes, "agreement.pdf") or []
    items += _attachment(certificate_pdf_bytes, "signature-record.pdf") or []
    return items or None


_SIGN_LINK = {
    "subject": "An agreement is ready for your signature",
    "title": "An agreement is ready for your signature",
    "line": "Open it below, read it, and sign with one click.",
    "button": "Read and sign",
    "note": "The link is for you and works for a limited time. If you were not expecting this, you can ignore this email.",
}


async def send_sign_link(*, to: str, link: str, title: str) -> None:
    """Email the recipient the single-use link to read and sign the agreement."""
    t = _SIGN_LINK
    body = (
        el.heading(t["title"])
        + el.serif_line(title)
        + el.paragraph(t["line"])
        + el.button(link, t["button"])
        + el.muted(t["note"])
    )
    await send_email(to=to, subject=t["subject"], html=el.shell(body, preheader=t["line"]))


_EXECUTED = {
    "subject": "Your signed agreement",
    "title": "Your signed agreement",
    "line": "Your agreement is signed. A copy is attached and is also saved in your account.",
    "note": "Nothing further is needed from you. If you have a question, just reply to this email.",
}


async def send_executed_copy(
    *, to: str, title: str, pdf_bytes: bytes | None, certificate_pdf_bytes: bytes | None = None
) -> None:
    """Email the client their executed copy (PDF attached when available), plus the companion Signature
    record certificate for the upload path (0.97.0)."""
    t = _EXECUTED
    body = el.heading(t["title"]) + el.serif_line(title) + el.paragraph(t["line"]) + el.muted(t["note"])
    await send_email(
        to=to,
        subject=t["subject"],
        html=el.shell(body, preheader=t["line"]),
        attachments=_attachments(pdf_bytes, certificate_pdf_bytes),
    )


_DELIVERED = {
    "subject": "A signed document has been shared with you",
    "title": "A signed document",
    "line_named": "{sender} sent you a signed copy. It is attached below.",
    "line_plain": "A signed copy was shared with you. It is attached below.",
    "note": "If you were not expecting this, you can ignore this email.",
}


async def send_delivered_copy(
    *,
    to: str,
    title: str,
    pdf_bytes: bytes | None,
    certificate_pdf_bytes: bytes | None = None,
    sender_name: str | None = None,
) -> None:
    """Deliver an owner's signed document to a recipient (plain delivery; the recipient needs no account),
    plus the companion Signature record certificate for the upload path (0.97.0). Names the sender when
    known (it reads warmer than "Someone"); falls back to a neutral line otherwise."""
    t = _DELIVERED
    line = t["line_named"].format(sender=sender_name) if sender_name else t["line_plain"]
    body = el.heading(t["title"]) + el.serif_line(title) + el.paragraph(line) + el.muted(t["note"])
    await send_email(
        to=to,
        subject=t["subject"],
        html=el.shell(body, preheader=line),
        attachments=_attachments(pdf_bytes, certificate_pdf_bytes),
    )


async def send_operator_executed(
    *,
    to: str,
    title: str,
    agreement_id: str,
    signer_email: str,
    signer_name: str,
    document_sha256: str,
    pdf_bytes: bytes | None,
    certificate_pdf_bytes: bytes | None = None,
) -> None:
    """Notify Stiliyan that an agreement was signed, with the eIDAS evidence + the PDF (and, for the upload
    path, the Signature record certificate) attached."""
    body = (
        el.heading("Agreement signed")
        + el.serif_line(title)
        + f'<p style="margin:0 0 8px;color:{el.INK};"><strong>Signer:</strong> '
        f"{_html.escape(signer_name)} ({_html.escape(signer_email)})</p>"
        + f'<p style="margin:0 0 4px;color:{el.MUTED};font-size:13px;">agreement {_html.escape(agreement_id)}</p>'
        + f'<p style="margin:0;color:{el.MUTED};font-size:12px;">document sha256 {_html.escape(document_sha256)}</p>'
    )
    await send_email(
        to=to,
        subject=f"Agreement signed: {title}",
        html=el.shell(body),
        attachments=_attachments(pdf_bytes, certificate_pdf_bytes),
    )
