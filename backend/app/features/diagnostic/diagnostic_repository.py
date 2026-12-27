"""DB access for diagnostic sessions + messages. Flush, never commit (the boundary owns the tx).

The background report job runs outside a request, so it opens its own session and commits itself;
it still goes through this repository for all reads/writes.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.app_settings import AppSetting
from app.db.models.diagnostic import (
    STATUS_AWAITING_VERIFICATION,
    STATUS_COMPLETED,
    STATUS_IN_PROGRESS,
    STATUS_VERIFIED,
    DiagnosticMessage,
    DiagnosticSession,
)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


class DiagnosticRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        """The shared request session, so a sibling feature can reconcile in the same transaction
        (the matching cache is cleared/re-scored atomically with a diagnostic delete)."""
        return self._session

    async def create_session(self, *, user_id: uuid.UUID | None = None) -> DiagnosticSession:
        session = DiagnosticSession(user_id=user_id)
        self._session.add(session)
        await self._session.flush()
        return session

    async def get_session(self, session_id: uuid.UUID) -> DiagnosticSession | None:
        return await self._session.scalar(
            select(DiagnosticSession).where(DiagnosticSession.id == session_id)
        )

    async def get_session_for_update(self, session_id: uuid.UUID) -> DiagnosticSession | None:
        """Row-locked read for state transitions (verify, report persist) so concurrent writers serialise."""
        return await self._session.scalar(
            select(DiagnosticSession).where(DiagnosticSession.id == session_id).with_for_update()
        )

    async def get_session_with_messages(
        self, session_id: uuid.UUID, *, for_update: bool = False
    ) -> DiagnosticSession | None:
        stmt = (
            select(DiagnosticSession)
            .where(DiagnosticSession.id == session_id)
            .options(selectinload(DiagnosticSession.messages))
        )
        if for_update:
            stmt = stmt.with_for_update(of=DiagnosticSession)  # lock the session row; messages load unlocked
        return await self._session.scalar(stmt)

    async def add_message(
        self, *, session_id: uuid.UUID, role: str, content: str, sequence: int, question_key: str | None = None
    ) -> DiagnosticMessage:
        message = DiagnosticMessage(
            session_id=session_id, role=role, content=content, sequence=sequence, question_key=question_key
        )
        self._session.add(message)
        await self._session.flush()
        return message

    async def persist_turn(
        self,
        session: DiagnosticSession,
        *,
        shared_memory: dict,
        covered_topics: dict,
        status: str | None = None,
        unclear_strikes: int | None = None,
    ) -> None:
        session.shared_memory = shared_memory
        session.covered_topics = covered_topics
        if status is not None:
            session.status = status
        if unclear_strikes is not None:
            session.unclear_strikes = unclear_strikes
        await self._session.flush()

    async def mark_verified(self, session: DiagnosticSession, *, email: str) -> None:
        session.email = email
        session.status = STATUS_VERIFIED
        session.verified_at = _now()
        await self._session.flush()

    async def mark_report(
        self,
        session: DiagnosticSession,
        *,
        report_md: str,
        business_fingerprint: str | None = None,
        moderation_flag: str | None = None,
    ) -> None:
        session.report_md = report_md
        session.business_fingerprint = business_fingerprint
        if moderation_flag is not None:
            session.moderation_flag = moderation_flag  # queryable flag (findable in /admin)
        session.status = STATUS_COMPLETED
        session.completed_at = _now()
        await self._session.flush()

    async def set_wish(self, session: DiagnosticSession, *, wish: str | None) -> None:
        if wish is not None:
            session.wish_box = wish
        await self._session.flush()

    async def get_int_setting(self, key: str, default: int) -> int:
        """Read an integer from the JSONB app_settings store (operator-flippable), falling back safely."""
        value = await self._session.scalar(select(AppSetting.value).where(AppSetting.key == key))
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    # ── re-use policy (Feature 4.1) ──
    async def list_recent_completed(
        self,
        *,
        user_id: uuid.UUID | None,
        email: str | None,
        since: datetime,
        exclude_id: uuid.UUID | None = None,
        limit: int = 2,
    ) -> list[DiagnosticSession]:
        """In-retention `completed` diagnostics for an identity, newest first — the prior_context source.

        Scoped by user_id when signed in, else by the verified email. Out-of-retention priors are
        excluded so continuity never reads a session the retention sweep would purge.
        """
        if user_id is None and not email:
            return []
        stmt = select(DiagnosticSession).where(
            DiagnosticSession.status == STATUS_COMPLETED,
            DiagnosticSession.report_md.isnot(None),
            DiagnosticSession.completed_at >= since,
        )
        stmt = stmt.where(DiagnosticSession.user_id == user_id) if user_id is not None else stmt.where(
            DiagnosticSession.email == email
        )
        if exclude_id is not None:
            stmt = stmt.where(DiagnosticSession.id != exclude_id)
        stmt = stmt.order_by(DiagnosticSession.completed_at.desc()).limit(limit)
        return list(await self._session.scalars(stmt))

    async def get_latest_completed_for_business(
        self, *, email: str, fingerprint: str, exclude_id: uuid.UUID
    ) -> DiagnosticSession | None:
        """Most recent `completed` report for this verified email AND the SAME business fingerprint.

        Matching the fingerprint (not just the email) means a multi-business owner who hits the cooldown
        or cap on one business is re-served that business's report, never another business's assessment.
        """
        return await self._session.scalar(
            select(DiagnosticSession)
            .where(
                DiagnosticSession.email == email,
                DiagnosticSession.status == STATUS_COMPLETED,
                DiagnosticSession.report_md.isnot(None),
                DiagnosticSession.business_fingerprint == fingerprint,
                DiagnosticSession.id != exclude_id,
            )
            .order_by(DiagnosticSession.completed_at.desc())
            .limit(1)
        )

    async def get_last_completed_for_user(self, user_id: uuid.UUID) -> DiagnosticSession | None:
        """The owner's most recent completed diagnostic, for the pre-interview cooldown gate (newest first).
        Keep-latest means there is at most one, but the order_by keeps this robust against any transient
        overlap (e.g. a just-completed run before its replace sweep commits)."""
        return await self._session.scalar(
            select(DiagnosticSession)
            .where(
                DiagnosticSession.user_id == user_id,
                DiagnosticSession.status == STATUS_COMPLETED,
            )
            .order_by(DiagnosticSession.completed_at.desc())
            .limit(1)
        )

    async def get_active_for_user(
        self, user_id: uuid.UUID, *, since: datetime
    ) -> DiagnosticSession | None:
        """The owner's latest resumable (non-terminal) diagnostic, newest first, messages eager-loaded.

        Resume scope: an unfinished interview (`in_progress`/`awaiting_verification`) counts only while
        it is inside the resume window (`updated_at >= since`); a `verified` session (its report is
        generating) is always eligible (the zombie sweep finishes it; the stale sweep never purges it).
        Keyed by `user_id` only, so the result is ownership-scoped by construction. Messages load so the
        service can read the last interviewer message (the current unanswered question) without a re-query.
        """
        return await self._session.scalar(
            select(DiagnosticSession)
            .where(
                DiagnosticSession.user_id == user_id,
                or_(
                    DiagnosticSession.status == STATUS_VERIFIED,
                    and_(
                        DiagnosticSession.status.in_(
                            [STATUS_IN_PROGRESS, STATUS_AWAITING_VERIFICATION]
                        ),
                        DiagnosticSession.updated_at >= since,
                    ),
                ),
            )
            .options(selectinload(DiagnosticSession.messages))
            .order_by(DiagnosticSession.updated_at.desc())
            .limit(1)
        )

    async def delete_others_for_user(self, user_id: uuid.UUID, *, keep_id: uuid.UUID) -> int:
        """Keep-latest: erase all of the user's diagnostics EXCEPT keep_id (messages cascade via the FK).
        Returns rows deleted. Called when a new diagnostic completes, so the owner keeps only the newest."""
        result = await self._session.execute(
            delete(DiagnosticSession).where(
                DiagnosticSession.user_id == user_id,
                DiagnosticSession.id != keep_id,
            )
        )
        await self._session.flush()
        return result.rowcount or 0

    async def find_orphaned_generations(self) -> list[DiagnosticSession]:
        """Verified sessions whose report never landed (a crash mid-generation)."""
        result = await self._session.scalars(
            select(DiagnosticSession).where(
                DiagnosticSession.status == STATUS_VERIFIED,
                DiagnosticSession.report_md.is_(None),
            )
        )
        return list(result)

    async def delete_stale_unfinished(self, *, older_than: datetime) -> list[uuid.UUID | None]:
        """Purge unfinished sessions left untouched past the resume window (`older_than`, 0.136.0).

        An unfinished interview stays resumable until `older_than` (now the operator-set resume window,
        not a hardcoded day); only then is it abandoned and purged. Returns the owner `user_id` of every
        purged session (one entry per row; may include None for a legacy anonymous session and
        duplicates), so the sweep can reconcile each affected owner's match cache in the same
        transaction. `len()` is the purged-session count.
        """
        result = await self._session.execute(
            delete(DiagnosticSession)
            .where(
                DiagnosticSession.status.in_([STATUS_IN_PROGRESS, STATUS_AWAITING_VERIFICATION]),
                DiagnosticSession.updated_at < older_than,
            )
            .returning(DiagnosticSession.user_id)
        )
        await self._session.flush()
        return list(result.scalars().all())

    async def delete_expired_completed(self, *, older_than: datetime) -> list[uuid.UUID | None]:
        """Retention sweep: purge `completed` email-attached sessions inactive beyond the window.

        Lawful-basis retention (Feature 4.1 GDPR): a finished, email-attached diagnostic is kept only
        while it is still useful for continuity + follow-up. Messages cascade. Returns the owner `user_id`
        of every purged session (one per row) so the sweep reconciles each affected owner's match cache;
        `len()` is the purged-session count.
        """
        result = await self._session.execute(
            delete(DiagnosticSession)
            .where(
                DiagnosticSession.status == STATUS_COMPLETED,
                DiagnosticSession.email.isnot(None),
                DiagnosticSession.updated_at < older_than,
            )
            .returning(DiagnosticSession.user_id)
        )
        await self._session.flush()
        return list(result.scalars().all())
