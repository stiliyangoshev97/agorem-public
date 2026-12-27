"""Transactional email via Resend, sent off the event loop with a hard timeout.

Localised, branded templates (login code, diagnostic code, the assessment, agreement copy, operator
summary) are built by the features that send them on the shared `core/email_layout` shell. In dev
(no RESEND_API_KEY) emails are logged, not sent.
"""

from __future__ import annotations

import asyncio
import logging

from app.config import get_settings

logger = logging.getLogger(__name__)
_SEND_TIMEOUT_SECONDS = 5.0


def _send_sync(to: str, subject: str, html: str, attachments: list[dict] | None) -> None:
    import resend  # imported lazily so the app boots without the dep configured

    settings = get_settings()
    resend.api_key = settings.resend_api_key
    payload: dict = {"from": settings.email_from, "to": to, "subject": subject, "html": html}
    if attachments:
        payload["attachments"] = attachments
    resend.Emails.send(payload)


async def send_email(
    *, to: str, subject: str, html: str, attachments: list[dict] | None = None
) -> None:
    """Send an email (best-effort). Never blocks the loop; never raises to the caller's request path.

    `attachments` is an optional list of Resend attachments (`{"filename", "content"}`, content base64),
    used for the executed agreement PDF copy. A send failure is logged and swallowed (email is never on
    the critical path of a legal act).
    """
    settings = get_settings()
    if not settings.resend_api_key:
        logger.info(
            "[email:dev] to=%s subject=%s attachments=%d (not sent — no RESEND_API_KEY)",
            to, subject, len(attachments or []),
        )
        return
    try:
        await asyncio.wait_for(
            asyncio.to_thread(_send_sync, to, subject, html, attachments), timeout=_SEND_TIMEOUT_SECONDS
        )
    except (asyncio.TimeoutError, Exception) as exc:  # noqa: BLE001 — email is best-effort
        logger.warning("Email send failed (to=%s): %s", to, exc)
