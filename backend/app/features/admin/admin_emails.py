"""Account-moderation emails (deactivation + reactivation notices) on the branded shell.

Sent best-effort from the operator deactivate/reactivate action. Calm, no-hype voice, no dashes.
The user is told plainly what happened and that there is no further charge.
"""

from __future__ import annotations

from app.core import email_layout as el
from app.core.email import send_email

_DEACTIVATED = {
    "subject": "Your Agorem account has been deactivated",
    "title": "Your account has been deactivated",
    "line1": "We have deactivated your Agorem account. You can no longer sign in or use the products.",
    "line2": "Your subscription has been cancelled, so you will not be charged again.",
    "note": "If you think this is a mistake, reply to this email and we will look into it.",
}

_REACTIVATED = {
    "subject": "Your Agorem account is active again",
    "title": "Your account is active again",
    "line1": "Your Agorem account has been reactivated. You can sign in again.",
    "line2": "Your subscription was cancelled when the account was deactivated. If you want a plan again, you can subscribe from your account.",
    "note": "",
}


async def _send_notice(*, to: str, copy: dict) -> None:
    body = el.heading(copy["title"]) + el.paragraph(copy["line1"]) + el.paragraph(copy["line2"])
    if copy["note"]:
        body += el.muted(copy["note"])
    await send_email(to=to, subject=copy["subject"], html=el.shell(body, preheader=copy["line1"]))


async def send_account_deactivated_email(*, to: str) -> None:
    await _send_notice(to=to, copy=_DEACTIVATED)


async def send_account_reactivated_email(*, to: str) -> None:
    await _send_notice(to=to, copy=_REACTIVATED)
