"""Feedback business logic: validate + store a client's note, then best-effort thank the client and notify the operator.

No AI, no spend, no voice gate (the message is the client's own words: sanitised + capped, not de-dashed).
There is no once-per-product limit; an exact-duplicate submission (same user, product, kind, message)
within 24h is idempotent (no second row, and no second email of either kind). Both kinds behave the same.
The client thank-you is always-on (no toggle); the operator notification is gated by its per-kind setting.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.config import get_settings
from app.core.exceptions import NotFoundException, ValidationException
from app.core.sanitize import sanitize_text
from app.db.models.feedback import ProductFeedback
from app.features.feedback import feedback_schemas as s
from app.features.feedback.feedback_emails import (
    send_feedback_confirmation,
    send_feedback_notification,
)
from app.features.feedback.feedback_repository import FeedbackRepository

logger = logging.getLogger(__name__)

_EMAIL_NOTIFY_KEY = "feedback_email_notify"


def _en_title(content: dict[str, Any] | None, fallback: str) -> str:
    """The product's English title for the operator notification, falling back to the slug."""
    title = str((((content or {}).get("en")) or {}).get("title", "")).strip()
    return title or fallback


class FeedbackService:
    def __init__(self, repository: FeedbackRepository) -> None:
        self._repo = repository

    async def submit(
        self, *, user_id: uuid.UUID, data: s.FeedbackCreateRequest
    ) -> s.FeedbackCreateResponse:
        product = await self._repo.get_product_by_slug(data.product_slug)
        if product is None:
            raise NotFoundException("No such product")

        # The 2000-char ceiling is enforced at the schema (a longer body is a 422); after sanitise the
        # message can only be shorter, so here we only refuse one that sanitises to empty (e.g. just tags).
        message = sanitize_text(data.message)
        if not message:
            raise ValidationException("Please write a message.")

        existing = await self._repo.recent_duplicate(
            user_id=user_id, product_id=product.id, kind=data.kind, message=message
        )
        if existing is not None:
            return s.FeedbackCreateResponse(id=str(existing.id))

        feedback = await self._repo.create(
            ProductFeedback(
                id=uuid.uuid4(),
                user_id=user_id,
                product_id=product.id,
                product_slug=product.slug,
                kind=data.kind,
                useful=data.useful if data.kind == "feedback" else None,
                message=message,
            )
        )

        # Only this new-row branch sends mail (the 24h-duplicate above returned earlier), so a re-sent
        # identical note never re-emails the client or the operator.
        user = await self._repo.get_user(user_id)
        client_email = user.email if user is not None else ""
        product_title = _en_title(product.content, product.slug)
        await self._send_client_confirmation(
            to=client_email, kind=data.kind, product_title=product_title
        )
        await self._maybe_notify_operator(
            kind=data.kind,
            product_title=product_title,
            client_email=client_email,
            message=message,
            useful=feedback.useful,
        )
        return s.FeedbackCreateResponse(id=str(feedback.id))

    async def _send_client_confirmation(
        self, *, to: str, kind: str, product_title: str
    ) -> None:
        """Thank the submitting client (always-on, best-effort: a send failure never fails the request)."""
        if not to:
            return
        try:
            await send_feedback_confirmation(to=to, kind=kind, product_title=product_title)
        except Exception:  # noqa: BLE001 — a confirmation email must never break a stored submission
            logger.warning("feedback client confirmation email failed", exc_info=True)

    async def _maybe_notify_operator(
        self, *, kind: str, product_title: str, client_email: str, message: str, useful: bool | None
    ) -> None:
        notify = await self._repo.get_setting(_EMAIL_NOTIFY_KEY)
        enabled = notify.get(kind, True) if isinstance(notify, dict) else True
        recipients = get_settings().admin_email_list
        if not enabled or not recipients:
            return
        await send_feedback_notification(  # best-effort; never raises
            to=recipients[0],
            kind=kind,
            product_title=product_title,
            client_email=client_email or "(unknown)",
            message=message,
            useful=useful,
        )
