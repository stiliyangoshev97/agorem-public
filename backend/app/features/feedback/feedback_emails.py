"""Emails for a new client feedback or problem report: an operator notification, and a client thank-you.

Both best-effort (send_email never raises to the request path). The operator notification shows the
client's message verbatim, HTML-escaped (the client's own words, never de-dashed or voice-gated). The
client confirmation is Agorem's own on-voice copy: a calm thank-you that confirms we received the
message and promises no fix, date, credits, or compensation.
"""

from __future__ import annotations

import html

from app.core import email_layout as el
from app.core.email import send_email

_TITLE = {"feedback": "New product feedback", "problem": "New problem report"}

# Client thank-you, lightly tailored by kind: (heading, body with a {product} slot, preheader).
_CONFIRM = {
    "feedback": (
        "Thank you for your feedback",
        "Thank you for telling us how {product} is going. A real person reads every note, and it shapes what we build next.",
        "We have your feedback. Thank you.",
    ),
    "problem": (
        "Thank you, we have your report",
        "Thank you for letting us know something went wrong with {product}. We have your report, and we will look into it.",
        "We have your report. Thank you.",
    ),
}
_CONFIRM_DEFAULT = (
    "Thank you for your message",
    "Thank you for your message about {product}. A real person reads every one.",
    "We have your message. Thank you.",
)


async def send_feedback_notification(
    *, to: str, kind: str, product_title: str, client_email: str, message: str, useful: bool | None
) -> None:
    """Tell the operator a client left feedback or reported a problem on a product."""
    heading = _TITLE.get(kind, "New product message")
    lines = [
        el.heading(heading),
        el.paragraph(f"Product: {html.escape(product_title)}."),
        el.paragraph(f"From: {html.escape(client_email)}."),
    ]
    if useful is not None:
        lines.append(el.paragraph(f"Marked useful: {'yes' if useful else 'no'}."))
    lines.append(el.muted(html.escape(message)))
    lines.append(el.paragraph("You can read and manage this in the dashboard, under Feedback."))
    await send_email(to=to, subject=heading, html=el.shell("".join(lines)))


async def send_feedback_confirmation(*, to: str, kind: str, product_title: str) -> None:
    """Thank the client for the feedback or problem report they just sent. Best-effort, on-voice; it
    confirms receipt and promises no fix, date, credits, or compensation, only that we have the message."""
    headline, body_template, preheader = _CONFIRM.get(kind, _CONFIRM_DEFAULT)
    body = body_template.replace("{product}", product_title)  # el.paragraph escapes; never double-escape
    inner = "".join(
        [
            el.heading(headline),
            el.paragraph(body),
            el.paragraph("There is nothing you need to do."),
            el.muted("This is an automatic note to confirm we received your message. You do not need to reply to it."),
        ]
    )
    await send_email(to=to, subject=headline, html=el.shell(inner, preheader=preheader))
