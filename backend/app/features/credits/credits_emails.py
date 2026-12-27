"""Credit + subscription lifecycle emails on the branded shell.

Sent best-effort from the Stripe webhook handlers, once per event on first processing: a subscription
started, renewed, set to end, or ended; a successful top-up; a failed payment. Agorem speaks in credits
and dates here, never euro prices (the euro figure lives on Stripe's receipt), so the no-price voice
rule holds. Dates render as words, so no hyphenated ISO date reaches client copy.
"""

from __future__ import annotations

from datetime import datetime

from app.core import email_layout as el
from app.core.email import send_email

_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

_PERIOD = {"monthly": "month", "annual": "year"}


def _fmt_date(dt: datetime | None) -> str:
    if dt is None:
        return ""
    return f"{dt.day} {_MONTHS[dt.month - 1]} {dt.year}"


def _period(interval: str | None) -> str:
    return _PERIOD.get(interval or "monthly", _PERIOD["monthly"])


async def send_subscription_started_email(*, to: str, interval: str, plan_credits: int) -> None:
    period = _period(interval)
    subject = title = "Your subscription is active"
    line = (
        f"You have {plan_credits} credits to use this {period}, and they refresh at the start "
        f"of each {period}. You can spend them on any product."
    )
    body = el.heading(title) + el.paragraph(line)
    await send_email(to=to, subject=subject, html=el.shell(body, preheader=line))


async def send_subscription_renewed_email(
    *, to: str, interval: str, plan_credits: int, period_end: datetime | None
) -> None:
    period = _period(interval)
    date = _fmt_date(period_end)
    subject = title = "Your credits are refreshed"
    line = f"You have {plan_credits} credits again for this {period}."
    if date:
        line += f" Your next renewal is {date}."
    body = el.heading(title) + el.paragraph(line)
    await send_email(to=to, subject=subject, html=el.shell(body, preheader=line))


async def send_subscription_canceled_scheduled_email(*, to: str, period_end: datetime | None) -> None:
    date = _fmt_date(period_end)
    subject = title = "Your subscription is set to end"
    when = f" on {date}" if date else " at the end of the current period"
    line = (
        f"Your subscription will end{when}. You keep full access until then. After that your credits "
        f"stay safe and pause until you subscribe again."
    )
    body = el.heading(title) + el.paragraph(line)
    await send_email(to=to, subject=subject, html=el.shell(body, preheader=line))


async def send_subscription_ended_email(*, to: str) -> None:
    subject = title = "Your subscription has ended"
    line = (
        "Your monthly credits stop here. The credits you bought are safe in your balance, and you "
        "can use them again as soon as you subscribe. Resubscribe whenever you like."
    )
    body = el.heading(title) + el.paragraph(line)
    await send_email(to=to, subject=subject, html=el.shell(body, preheader=line))


async def send_topup_email(*, to: str, credits_added: int, balance_after: int) -> None:
    subject = title = "Your credits are ready"
    line = (
        f"We added {credits_added} credits to your account. Your balance is now {balance_after} "
        f"credits. You can use them on any product while your subscription is active."
    )
    body = el.heading(title) + el.paragraph(line)
    await send_email(to=to, subject=subject, html=el.shell(body, preheader=line))


async def send_payment_failed_email(*, to: str, account_url: str) -> None:
    subject = title = "We could not process your payment"
    line = (
        "Your latest subscription payment did not go through. Your access continues for now while "
        "we retry. To keep your subscription, update your card from your account."
    )
    cta = "Go to your account"
    body = el.heading(title) + el.paragraph(line) + el.button(account_url, cta)
    await send_email(to=to, subject=subject, html=el.shell(body, preheader=line))
