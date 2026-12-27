"""Diagnostic business logic: drive the agent graphs, persist the shared memory, gate the report.

Identity-first (0.70.0): start/answer/verify require a signed-in account (no anonymous AI spend). The
request-scoped methods (start/answer/verify/wish/get) use the injected session. Report generation runs
as a background job in its OWN short-lived session (so a poller/SSE sees progress), streaming section
events over the bus. No HTTP concepts here; the controller maps errors + responses.
"""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.agents.diagnostic import nodes, prompts
from app.agents.diagnostic.graph import interview_graph
from app.agents.diagnostic.state import empty_covered, empty_memory
from app.agents.hard_rules import sanitize_voice
from app.config import get_settings
from app.core import jobs, report_cap
from app.core.dependencies import AuthIdentity, is_operator_email
from app.core.events import event_bus
from app.core.exceptions import ConflictException, ForbiddenException, NotFoundException, ValidationException
from app.core.request_context import use_request_context
from app.core.sanitize import sanitize_text
from app.db.models.diagnostic import (
    MODERATION_FLAG_ILLEGAL,
    STATUS_AWAITING_VERIFICATION,
    STATUS_COMPLETED,
    STATUS_IN_PROGRESS,
    STATUS_VERIFIED,
    DiagnosticSession,
)
from app.db.session import async_session_factory
from app.features.diagnostic import diagnostic_emails
from app.features.diagnostic.diagnostic_repository import DiagnosticRepository

logger = logging.getLogger(__name__)

_VISIBILITY_TRIES = 12  # bounded wait for the verify commit to be visible to the background job
_VISIBILITY_DELAY = 0.25
_MATCH_TIMEOUT = 45.0  # wall-clock cap on the post-completion matching recompute (one small extraction call)
TERMINAL_EVENTS = frozenset({"report_ready", "report_error"})

# Re-use policy defaults (operator-flippable via app_settings; admin tunes them in Slice B).
DEFAULT_COOLDOWN_DAYS = 14
DEFAULT_RETENTION_MONTHS = 24
DEFAULT_RESUME_WINDOW_HOURS = 72  # how long an unfinished diagnostic stays resumable before the sweep purges it
DEFAULT_UNCLEAR_STRIKE_LIMIT = 3  # consecutive unintelligible answers that end the run (then the 14-day cooldown)
_DAYS_PER_MONTH = 30  # retention is a coarse inactivity clock; an approximate month is fine.

# Topics that define a business identity (for the re-run fingerprint) + the continuity summary.
_FINGERPRINT_TOPICS = ("business", "repetitive_work", "process_steps")
_PRIOR_TOPICS = ("business", "repetitive_work", "value_of_solving")
_FINGERPRINT_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "they", "their", "them", "our", "you", "your",
        "are", "was", "were", "has", "have", "had", "will", "would", "what", "when", "where", "which",
        "how", "does", "done", "into", "from", "not", "but", "all", "any", "can", "get", "got", "out",
        "one", "two", "its", "also", "than", "then", "some", "much", "many", "over", "about", "work",
    }
)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


@dataclass(frozen=True)
class _ReusePayload:
    """A prior report to copy onto a new session (soft cooldown / cap re-serve)."""

    report_md: str


@dataclass(frozen=True)
class StartResult:
    """The outcome of starting a diagnostic: either a fresh interview, or the cooldown short-circuit
    (the owner has a recent completed report, so no interview runs and no AI is spent)."""

    session: DiagnosticSession | None = None
    question: str | None = None
    cooldown_session_id: uuid.UUID | None = None
    available_at: datetime | None = None
    cooldown_wish_submitted: bool = False  # the existing completed session already carries a wish


@dataclass(frozen=True)
class ActiveResult:
    """The owner's resumable diagnostic (or none). `question` is the current unanswered question for an
    in-progress interview; it is None for awaiting_verification/verified (the client routes by status)."""

    session: DiagnosticSession | None = None
    question: str | None = None


def _current_question(session: DiagnosticSession) -> str:
    """The last interviewer message: the question the owner has not answered yet (the resume target).

    Requires the session's messages to be eager-loaded (resume reads come through get_active_for_user,
    which selectinloads them)."""
    for message in reversed(session.messages):
        if message.role == "interviewer":
            return message.content
    return ""


def _is_garbage_answer(text: str) -> bool:
    """Only the blatant cases (a real terse or numeric answer must pass: "yes", "12", "10 hours"). Subtler
    nonsense is caught by the end-of-interview moderation pass, where the whole picture is in view."""
    compact = re.sub(r"\s+", "", text)
    return len(compact) >= 4 and len(set(compact.lower())) <= 1  # "aaaa", "....", "!!!!"


def business_fingerprint(shared_memory: dict | None) -> str | None:
    """A lightweight, normalised business identity from the shared memory (name + sector + activity).

    A sorted set of significant tokens over the identity-defining topics. Deterministic, so two honest
    descriptions of the same business match; thin/ambiguous memory yields None (the cooldown fails open).

    Accents are folded (NFKD, drop combining marks) before tokenizing, so an accented token folds whole
    instead of being truncated or dropped by the ASCII matcher.

    This is a frozen matching contract: changing the topic set, the folding, or the stopwords makes
    already-stored fingerprints incomparable, which silently disables the cooldown for pre-change reports
    (it only ever fails open to a fresh generation, never to a wrong block) until those reports age out.
    """
    topics = (shared_memory or {}).get("topics") or {}
    raw = " ".join(str(topics.get(key) or "") for key in _FINGERPRINT_TOPICS).lower()
    folded = "".join(c for c in unicodedata.normalize("NFKD", raw) if not unicodedata.combining(c))
    tokens = sorted({t for t in re.findall(r"[a-z0-9]{3,}", folded) if t not in _FINGERPRINT_STOPWORDS})
    if len(tokens) < 3:
        return None
    return " ".join(tokens)[:512]


def _condense_memory(shared_memory: dict | None) -> str:
    topics = (shared_memory or {}).get("topics") or {}
    parts = [str(topics.get(key) or "").strip()[:240] for key in _PRIOR_TOPICS if topics.get(key)]
    return " ".join(p for p in parts if p)[:700]


async def build_prior_context(
    repo: DiagnosticRepository,
    *,
    user_id: uuid.UUID | None,
    email: str | None,
    exclude_id: uuid.UUID,
) -> str:
    """Compact, sanitised continuity from this identity's recent in-retention diagnostics.

    Used both in-request (start, signed-in) and in the background report job. Nodes stay pure: this
    pre-loads the text and the service places it on the graph state. Bounded to 1 to 2 priors.
    """
    retention_months = await repo.get_int_setting(
        "diagnostic_verified_retention_months", DEFAULT_RETENTION_MONTHS
    )
    since = _now() - timedelta(days=_DAYS_PER_MONTH * retention_months)
    priors = await repo.list_recent_completed(
        user_id=user_id, email=email, since=since, exclude_id=exclude_id, limit=2
    )
    blocks: list[str] = []
    for prior in priors:
        summary = _condense_memory(prior.shared_memory)
        if not summary:
            continue
        blocks.append(sanitize_text(f"Earlier diagnostic. {summary}"))
    return "\n\n".join(b for b in blocks if b)


class DiagnosticService:
    def __init__(self, repository: DiagnosticRepository) -> None:
        self._repo = repository

    async def start(self, *, user_id: uuid.UUID, email: str) -> StartResult:
        # Identity-first (0.70.0): the route requires auth and the passwordless login already cleared a
        # Turnstile bot check, so the interview needs no separate Turnstile and never spends on an anonymous.

        # Pre-interview cooldown gate: a recent completed diagnostic short-circuits to the existing report,
        # spending nothing. Per-owner (the rare multi-business case waits the cooldown; see BRD). The operator
        # (by his authenticated email) is exempt so he can test freely; the global AI-spend ceiling still applies.
        if not is_operator_email(email):
            last = await self._repo.get_last_completed_for_user(user_id)
            if last is not None and last.completed_at is not None:
                cooldown_days = await self._repo.get_int_setting(
                    "diagnostic_rerun_cooldown_days", DEFAULT_COOLDOWN_DAYS
                )
                available_at = last.completed_at + timedelta(days=cooldown_days)
                if _now() < available_at:
                    return StartResult(
                        cooldown_session_id=last.id,
                        available_at=available_at,
                        cooldown_wish_submitted=last.wish_box is not None,
                    )

        # Resume-dedup (0.136.0): an existing in-progress interview is resumed (returned with its current
        # question), never duplicated. Bounded to the resume window, so a long-abandoned session (which the
        # sweep will purge) is not silently revived. No AI runs: it replays the saved conversation.
        existing = await self.get_active(user_id=user_id)
        if existing.session is not None and existing.session.status == STATUS_IN_PROGRESS:
            return StartResult(session=existing.session, question=existing.question)

        session = await self._repo.create_session(user_id=user_id)
        prior_context = await build_prior_context(
            self._repo, user_id=user_id, email=None, exclude_id=session.id
        )
        with use_request_context(user_id=user_id, session_id=session.id):
            result = await interview_graph.ainvoke(
                {
                    "shared_memory": empty_memory(),
                    "covered_topics": empty_covered(),
                    "transcript": [],
                    "latest_answer": "",
                    "turn_count": 0,
                    "prior_context": prior_context,
                }
            )
        question = result.get("next_question") or prompts.canonical_question("business")
        question = sanitize_voice(question)
        question_key = result.get("question_key") or "business"

        await self._repo.persist_turn(
            session,
            shared_memory=result.get("shared_memory") or empty_memory(),
            covered_topics=result.get("covered_topics") or empty_covered(),
            status=STATUS_IN_PROGRESS,
        )
        await self._repo.add_message(
            session_id=session.id, role="interviewer", content=question, sequence=0, question_key=question_key
        )
        return StartResult(session=session, question=question)

    async def get_active(self, *, user_id: uuid.UUID) -> ActiveResult:
        """Resume resolve (0.136.0): the owner's single non-terminal diagnostic, or none. No LLM call.

        Reads the operator-set resume window, finds the latest unfinished/generating session for this
        user, and (for an in-progress interview) the last unanswered question. Ownership is by user_id,
        so the result cannot belong to anyone else."""
        hours = await self._repo.get_int_setting(
            "diagnostic_resume_window_hours", DEFAULT_RESUME_WINDOW_HOURS
        )
        session = await self._repo.get_active_for_user(user_id, since=_now() - timedelta(hours=hours))
        if session is None:
            return ActiveResult()
        question = _current_question(session) if session.status == STATUS_IN_PROGRESS else None
        return ActiveResult(session=session, question=question)

    async def answer(
        self, *, session_id: uuid.UUID, user_id: uuid.UUID, answer: str
    ) -> tuple[str, str | None, bool, bool]:
        """Returns (status, question, interview_complete, unclear). `unclear` holds the same question."""
        # Row-lock the session so two concurrent answers can't interleave (lost memory / dup sequence).
        session = await self._repo.get_session_with_messages(session_id, for_update=True)
        if session is None or session.user_id != user_id:
            raise NotFoundException("Diagnostic not found")  # ownership-scoped (no enumeration)
        if session.status != STATUS_IN_PROGRESS:
            raise ConflictException("This diagnostic is no longer taking answers")

        clean = sanitize_text(answer)
        if not clean:
            raise ValidationException("Please write a short answer")

        # Blatant junk (a single repeated character) is caught deterministically: no LLM call and no stored
        # message. It counts toward the gibberish strike limit exactly like any unintelligible answer.
        if _is_garbage_answer(clean):
            return await self._strike(session, session_id)

        transcript = [{"role": m.role, "content": m.content} for m in session.messages]
        turn_count = sum(1 for m in session.messages if m.role == "interviewer")

        # Messages are eager-loaded in sequence order, so the next sequence is the last + 1 (no extra query).
        seq = (session.messages[-1].sequence + 1) if session.messages else 0
        await self._repo.add_message(session_id=session_id, role="visitor", content=clean, sequence=seq)

        # Re-seed continuity each turn for signed-in visitors (every turn is a fresh graph invocation).
        prior_context = ""
        if session.user_id is not None:
            prior_context = await build_prior_context(
                self._repo, user_id=session.user_id, email=None, exclude_id=session_id
            )

        with use_request_context(user_id=session.user_id, session_id=session_id):
            result = await interview_graph.ainvoke(
                {
                    "shared_memory": session.shared_memory or empty_memory(),
                    "covered_topics": session.covered_topics or empty_covered(),
                    "transcript": transcript + [{"role": "visitor", "content": clean}],
                    "latest_answer": clean,
                    "turn_count": turn_count,
                    "prior_context": prior_context,
                }
            )

        # Gibberish the Interviewer judged unintelligible: hold the same question and strike (no advance,
        # no new interviewer message). The visitor's text is kept in the transcript as a record.
        if bool(result.get("answer_unclear")):
            return await self._strike(session, session_id)

        # A clear answer: reset the strike count and advance normally.
        complete = bool(result.get("interview_complete"))
        next_status = STATUS_AWAITING_VERIFICATION if complete else STATUS_IN_PROGRESS
        await self._repo.persist_turn(
            session,
            shared_memory=result.get("shared_memory") or session.shared_memory,
            covered_topics=result.get("covered_topics") or session.covered_topics,
            status=next_status,
            unclear_strikes=0,
        )

        next_question = None
        if not complete:
            next_question = sanitize_voice(result.get("next_question") or "")
            await self._repo.add_message(
                session_id=session_id,
                role="interviewer",
                content=next_question,
                sequence=seq + 1,
                question_key=result.get("question_key"),
            )
        return next_status, next_question, complete, False

    async def _strike(
        self, session: DiagnosticSession, session_id: uuid.UUID
    ) -> tuple[str, str | None, bool, bool]:
        """An unintelligible answer: increment the consecutive-strike count, hold the visitor on the same
        question (no new message), and at the operator-set limit force the run complete. The existing
        verify -> report path then yields the honest no-business/no-fit report and marks the run completed,
        so the 14-day cooldown applies (the block is the cooldown, not a separate mechanism)."""
        strikes = (session.unclear_strikes or 0) + 1
        limit = await self._repo.get_int_setting(
            "diagnostic_unclear_strike_limit", DEFAULT_UNCLEAR_STRIKE_LIMIT
        )
        if strikes >= limit:
            await self._repo.persist_turn(
                session,
                shared_memory=session.shared_memory,
                covered_topics=session.covered_topics,
                status=STATUS_AWAITING_VERIFICATION,
                unclear_strikes=strikes,
            )
            return STATUS_AWAITING_VERIFICATION, None, True, False
        await self._repo.persist_turn(
            session,
            shared_memory=session.shared_memory,
            covered_topics=session.covered_topics,
            status=STATUS_IN_PROGRESS,
            unclear_strikes=strikes,
        )
        return STATUS_IN_PROGRESS, _current_question(session), False, True

    async def verify(
        self, *, session_id: uuid.UUID, current_user: AuthIdentity
    ) -> tuple[str, bool]:
        # Identity-first (0.70.0): the owner proved his email at login (route requires auth), so verify is
        # cookie-proven, ownership-scoped, no code. It finalizes the session and spawns report generation.
        session = await self._repo.get_session(session_id)
        if session is None or session.user_id != current_user.id:
            raise NotFoundException("Diagnostic not found")  # ownership-scoped (no enumeration)
        if session.status in (STATUS_VERIFIED, STATUS_COMPLETED):
            return session.status, True  # idempotent: already unlocked
        if session.status != STATUS_AWAITING_VERIFICATION:
            raise ConflictException("This diagnostic is not ready for verification")

        # The decision runs under the session row lock so it is idempotent with the single-spawn +
        # zombie-sweep guarantees (at most one report per session, no double generation).
        locked = await self._repo.get_session_for_update(session_id)
        if locked is None or locked.user_id != current_user.id:
            raise NotFoundException("Diagnostic not found")
        if locked.status in (STATUS_VERIFIED, STATUS_COMPLETED):
            return locked.status, True
        await self._repo.mark_verified(locked, email=current_user.email)
        reuse = await self._decide_reuse(locked, current_user.email)  # backstop; the cooldown is gated at start
        jobs.spawn(session_id, lambda: run_report_generation(session_id, reuse=reuse))
        return STATUS_VERIFIED, True

    async def _decide_reuse(self, session: DiagnosticSession, email: str) -> _ReusePayload | None:
        """Verify-time branch: per-email/day cap → soft same-business cooldown → else fresh generation.

        Both backstops re-serve the SAME business's prior report (never block, never 429). A thin or
        mismatched fingerprint fails open to a full new generation, so a multi-business owner is never
        stopped and is never shown another business's assessment.
        """
        cooldown_days = await self._repo.get_int_setting(
            "diagnostic_rerun_cooldown_days", DEFAULT_COOLDOWN_DAYS
        )
        # The operator (by his authenticated email) never consumes a daily slot and is never re-served.
        within_cap = True if is_operator_email(email) else report_cap.reserve_report_slot(email)

        fingerprint = business_fingerprint(session.shared_memory)
        prior = None
        if fingerprint:
            prior = await self._repo.get_latest_completed_for_business(
                email=email, fingerprint=fingerprint, exclude_id=session.id
            )

        if not within_cap:
            # Daily ceiling reached: re-serve this business's latest report if one exists, else generate
            # (the cap is a per-email backstop, not the cost wall, and never blocks a genuinely new business).
            if prior and prior.report_md:
                return _ReusePayload(report_md=prior.report_md)
            return None

        # Soft cooldown: same business, completed inside the window.
        if prior and prior.report_md and prior.completed_at:
            if prior.completed_at >= _now() - timedelta(days=cooldown_days):
                return _ReusePayload(report_md=prior.report_md)
        return None

    async def wish(self, *, session_id: uuid.UUID, user_id: uuid.UUID, wish: str) -> None:
        """One-shot, owner-only. Non-owner/unknown -> 404 (no enumeration); a wish already set -> 409
        (never overwritten). The schema guarantees `wish` is non-empty (1..1000, stripped)."""
        session = await self._repo.get_session(session_id)
        if session is None or session.user_id != user_id:
            raise NotFoundException("Diagnostic not found")  # ownership-scoped (no enumeration)
        if session.wish_box is not None:
            raise ConflictException("You have already sent a wish for this diagnostic", code="wish_already_submitted")
        await self._repo.set_wish(session, wish=sanitize_text(wish))

    async def get(self, *, session_id: uuid.UUID) -> DiagnosticSession:
        session = await self._repo.get_session_with_messages(session_id)
        if session is None:
            raise NotFoundException("Diagnostic not found")
        return session

    async def get_report(self, *, session_id: uuid.UUID) -> tuple[str, str | None, bool]:
        """(status, report_md, wish_submitted). 403 before verification (SPEC). wish_submitted lets the
        report screen hide the wish box once a wish exists, so the lock survives a page reload."""
        session = await self._repo.get_session(session_id)
        if session is None:
            raise NotFoundException("Diagnostic not found")
        if session.status not in (STATUS_VERIFIED, STATUS_COMPLETED):
            raise ForbiddenException("Verify your email to see the report")
        wish_submitted = session.wish_box is not None
        if session.status == STATUS_COMPLETED:
            return STATUS_COMPLETED, session.report_md, wish_submitted
        return "generating", None, wish_submitted

    async def stream_setup(self, *, session_id: uuid.UUID) -> dict | None:
        """Authorise an SSE subscriber. Returns a one-shot terminal payload if already completed, else None."""
        session = await self._repo.get_session(session_id)
        if session is None:
            raise NotFoundException("Diagnostic not found")
        if session.status not in (STATUS_VERIFIED, STATUS_COMPLETED):
            raise ForbiddenException("Verify your email to see the report")
        if session.status == STATUS_COMPLETED:
            return {"status": STATUS_COMPLETED, "report_md": session.report_md}
        return None


# ── Background report generation (own session; outside the request boundary) ──
async def run_report_generation(session_id: uuid.UUID, *, reuse: _ReusePayload | None = None) -> None:
    """Deliver the report (match, then assemble; or re-serve a prior one), persist, email, stream.

    Idempotent per session. `reuse` short-circuits the matcher with a prior report (soft cooldown / cap
    re-serve) and suppresses the duplicate operator email; the lead is the existing one, not a new one.
    """
    shared_memory: dict = {}
    user_id: uuid.UUID | None = None
    ready = False
    for _ in range(_VISIBILITY_TRIES):  # wait for the verify commit to land (race-safe)
        async with async_session_factory() as s:
            session = await DiagnosticRepository(s).get_session(session_id)
            if session is None:
                return
            if session.status == STATUS_COMPLETED or session.report_md:
                return  # already generated
            if session.status == STATUS_VERIFIED:
                shared_memory = session.shared_memory or {}
                user_id, ready = session.user_id, True
                break
        await asyncio.sleep(_VISIBILITY_DELAY)
    if not ready:
        logger.warning("Report generation: session %s never became verified-visible", session_id)
        return

    # Moderation: one cheap closed-set screen of the final picture before any evaluation/report spend.
    # Only on a fresh run (a re-served report was judged on its first run). Fallback 'ok' so a moderation
    # outage never blocks a real owner.
    moderation = "ok"
    if reuse is None:
        try:
            moderation = await asyncio.wait_for(
                nodes.classify_picture(shared_memory), timeout=_MATCH_TIMEOUT
            )
        except Exception as exc:  # noqa: BLE001 — moderation never blocks a real owner
            logger.warning("Moderation screen failed for %s, treating as ok: %s", session_id, exc)

    report_md: str | None = None
    matched: list[dict] = []
    flagged_illegal = moderation == "illegal"
    # A re-serve, or a non-ok picture, suppresses the fresh operator lead summary.
    suppress_operator = reuse is not None or moderation != "ok"
    if reuse is not None:
        report_md = reuse.report_md  # same business within cooldown: his cached matches still stand
    elif flagged_illegal:
        report_md = nodes.declined_report()
        logger.warning("Diagnostic %s flagged by moderation as illegal; report declined", session_id)
    elif moderation == "garbage":
        report_md = nodes.no_business_report()
    else:
        # The matcher runs BEFORE the session is marked completed (and before the report is assembled), so
        # a client polling status never sees 'completed' (and reveals the report) before the matches
        # exist. Best-effort + capped: a failure degrades to the keyword fallback inside the matcher, and
        # an empty result becomes the honest no-fit report. The single diagnostic -> matching coupling.
        await event_bus.emit(session_id, "progress", {"phase": "matching"})
        if user_id is not None:
            try:
                from app.features.matching.matching_service import recompute_for_user as _recompute_matches

                with use_request_context(user_id=user_id, session_id=session_id):
                    matched = await asyncio.wait_for(
                        _recompute_matches(user_id, session_id), timeout=_MATCH_TIMEOUT
                    )
            except Exception as exc:  # noqa: BLE001 — a background job must not crash the loop
                logger.warning(
                    "Matching failed for %s, assembling an honest no-fit report: %s", session_id, exc
                )
        report_md = nodes.assemble_report_md(matched)

    fingerprint = business_fingerprint(shared_memory)  # stored at completed for the next re-run match

    async with async_session_factory() as s:
        repo = DiagnosticRepository(s)
        session = await repo.get_session_for_update(session_id)  # lock + re-check: one report per session
        if session is None or session.status == STATUS_COMPLETED:
            return
        await repo.mark_report(
            session,
            report_md=report_md,
            business_fingerprint=fingerprint,
            moderation_flag=MODERATION_FLAG_ILLEGAL if flagged_illegal else None,
        )
        # Keep only the latest: this session is now the owner's single diagnostic, so drop his others in
        # the same transaction (the transcript cascades). The matches were recomputed for THIS session and
        # user_product_matches.source_session_id is ON DELETE SET NULL, so the matched products survive.
        if user_id is not None:
            await repo.delete_others_for_user(user_id, keep_id=session_id)
        await s.commit()
        email, wish = session.email, session.wish_box

    await event_bus.emit(
        session_id,
        "report_ready",
        {"status": STATUS_COMPLETED, "report_md": report_md},
    )

    settings = get_settings()
    # The visitor is emailed a real assessment only on an 'ok' run (no need to mail a decline / no-business note).
    if email and moderation == "ok":
        await diagnostic_emails.send_report_email(to=email, report_md=report_md)
    operator = settings.admin_email_list[0] if settings.admin_email_list else None
    if operator and not suppress_operator:
        await diagnostic_emails.send_operator_summary(
            to=operator,
            session_id=str(session_id),
            matched=[str(m.get("title") or "") for m in matched],
            email=email,
            shared_memory=shared_memory,
            report_md=report_md,
            wish_box=wish,
        )
    # Illegal content gets a content-free alert (never echo it), so the operator can review in /admin.
    if operator and flagged_illegal:
        await diagnostic_emails.send_flagged_alert(to=operator, session_id=str(session_id))


async def sweep() -> None:
    """Boot-time recovery: re-spawn orphaned generations; purge stale + out-of-retention sessions.

    A purge that removes a `completed` session shrinks its owner's diagnostic set, so the match cache
    must be reconciled (cleared or re-scored) in the same transaction, exactly as a user/operator delete
    does. Otherwise a retention purge would orphan "fits you" rows. Pure scoring, zero tokens.
    """
    from app.features.matching.matching_service import refresh_matches_after_delete

    async with async_session_factory() as s:
        repo = DiagnosticRepository(s)
        orphaned = await repo.find_orphaned_generations()
        resume_window_hours = await repo.get_int_setting(
            "diagnostic_resume_window_hours", DEFAULT_RESUME_WINDOW_HOURS
        )
        purged = await repo.delete_stale_unfinished(
            older_than=_now() - timedelta(hours=resume_window_hours)
        )
        retention_months = await repo.get_int_setting(
            "diagnostic_verified_retention_months", DEFAULT_RETENTION_MONTHS
        )
        expired = await repo.delete_expired_completed(
            older_than=_now() - timedelta(days=_DAYS_PER_MONTH * retention_months)
        )
        affected_users = {uid for uid in (*purged, *expired) if uid is not None}
        for user_id in affected_users:
            # A SAVEPOINT per owner so a single reconcile failure rolls back only that owner, never the
            # purge or the other reconciles (one hiccup must never undo the erasure the sweep performed).
            try:
                async with s.begin_nested():
                    await refresh_matches_after_delete(s, user_id)
            except Exception as exc:  # noqa: BLE001 — best-effort; the purge stands regardless
                logger.warning("Sweep match reconcile failed for %s: %s", user_id, exc)
        await s.commit()
    for session in orphaned:
        jobs.spawn(session.id, lambda sid=session.id: run_report_generation(sid))
    if orphaned or purged or expired:
        logger.info(
            "Diagnostic sweep: re-spawned %d generation(s), purged %d stale + %d out-of-retention "
            "session(s), reconciled %d owner(s)",
            len(orphaned),
            len(purged),
            len(expired),
            len(affected_users),
        )
