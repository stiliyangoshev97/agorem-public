"""Auth emails (login code + first-account welcome), on the branded shell. Calm, no-hype voice."""

from __future__ import annotations

from app.core import email_layout as el
from app.core.email import send_email

_LOGIN = {
    "subject": "Your sign-in code",
    "title": "Your sign-in code",
    "line": "Use the code below to sign in to Agorem. It expires in 10 minutes and works once.",
    "ignore": "If you did not request this, you can safely ignore this email.",
}

async def _send_code(*, to: str, code: str, copy: dict) -> None:
    body = el.heading(copy["title"]) + el.paragraph(copy["line"]) + el.code_box(code) + el.muted(copy["ignore"])
    await send_email(to=to, subject=copy["subject"], html=el.shell(body, preheader=copy["line"]))


async def send_login_code_email(*, to: str, code: str) -> None:
    await _send_code(to=to, code=code, copy=_LOGIN)


async def send_welcome_email(*, to: str, name: str | None, free_credits: int, diagnostic_url: str) -> None:
    """Welcome a brand-new account: lead with the free credits (the gift), then the free diagnostic as the
    one first step that aims them (the credits are the fuel, the diagnostic points them at the right
    product), so the email is one path with one button, not two competing options."""
    subject = "Welcome to Agorem"
    title = "You're in."
    greeting = f"Hello {name}," if name else ""
    if free_credits > 0:
        gift = f"You have {free_credits} free credits waiting, with no card needed."
        diag = (
            "Not sure where to spend them? Start with the free diagnostic. It reads your business and "
            "points you to the products that fit, so your credits go where they count."
        )
    else:
        gift = "Your account is ready."
        diag = (
            "Start with the free diagnostic. It reads your business and points you to the products that "
            "fit, or tells you honestly if none fit yet."
        )
    cta = "Begin the free diagnostic"
    body = el.heading(title)
    if greeting:
        body += el.paragraph(greeting)
    body += el.paragraph(gift) + el.paragraph(diag) + el.button(diagnostic_url, cta)
    await send_email(to=to, subject=subject, html=el.shell(body, preheader=gift))


async def send_account_deleted_email(*, to: str) -> None:
    """Confirm a right-to-erasure deletion: the personal data is gone, and the two things the law requires
    us to keep (financial records + signed agreements) are named plainly. Sent once, best-effort, to the
    address captured before the row is tombstoned."""
    subject = "Your account is closed"
    body = (
        el.heading("Your account is closed.")
        + el.paragraph("Your personal data is erased, exactly as you asked.")
        + el.paragraph(
            "The law requires us to keep two things: the records of any payments you made, and any "
            "agreements you signed. A signed agreement keeps its document, your email, and its date as "
            "frozen evidence, which is what makes a signature valid."
        )
        + el.paragraph("Thank you for using Agorem. If you come back one day, you will start fresh.")
        + el.muted("If you did not request this, contact us at contact@agorem.app.")
    )
    await send_email(
        to=to, subject=subject,
        html=el.shell(body, preheader="Your personal data is erased, exactly as you asked."),
    )
