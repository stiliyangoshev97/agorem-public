"""Knowledge Assistant business logic: configure (drop in sources, paid embed), then a public ask link.

Two charge points, the OWNER pays, both charge-then-execute-then-settle (mirroring the contract reader).
NO-AUTO-REFUND (0.97.0 drain-protection): once a charge commits it is FINAL on every outcome, including a
system failure; the settle and the boot sweep never credit-back. The only reversal is a manual operator grant
via Report a problem. Only a pre-charge refusal (a bad source, an owner with no spendable balance) is uncharged.
  - Embed (owner adds/replaces a source): validate + extract (422 before any charge) -> per-account caps
    (409 before charge) -> a `pending` knowledge_sources row -> charge committed with status='running' ->
    embed (OpenAI) + store chunks on a FRESH session (the request connection is freed across the call) ->
    a system failure marks the source failed and stays charged. The first source of an empty base also seeds
    the suggested questions (bundled into the same charge); removing the last source clears them again.
  - Ask (a visitor over the public link): resolve the token -> room-password gate -> per-assistant cap ->
    embed the question + retrieve top-k -> a content-free `knowledge_questions` row -> charge the OWNER
    committed with status='running' -> answer on a FRESH session -> a system failure marks the row failed and
    stays charged. The question + answer TEXT is never stored. An owner with no spendable balance degrades
    calmly BEFORE the charge (no answer, no charge, no 402 leaked to a stranger).

The boot sweep resolves any embed/question stranded by a crash to a terminal failed state (no credit-back;
the charge stands) and purges old content-free rows.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import secrets
import time
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

from fastapi import UploadFile

from app.agents.hard_rules import sanitize_voice
from app.agents.knowledge_answer.nodes import (
    classify_source_text,
    generate_suggested_questions,
    stream_answer,
)
from app.agents.knowledge_answer import prompts as answer_prompts
from app.config import get_settings
from app.core import uploads
from app.core.embeddings import LLMBudgetExceeded, guarded_embed
from app.core.exceptions import (
    ConflictException,
    NotAuthenticatedException,
    NotFoundException,
    PaymentException,
    ValidationException,
)
from app.core.request_context import use_request_context
from app.core.sanitize import sanitize_text
from app.core.security import create_room_pass, decode_room_pass, hash_secret, verify_secret
from app.db.models.knowledge_assistant import (
    KnowledgeAssistant,
    KnowledgeChunk,
    KnowledgeQuestion,
    KnowledgeSource,
)
from app.db.models.product import Product
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.credits.credits_service import CreditsService
from app.features.knowledge_assistant import knowledge_assistant_schemas as s
from app.features.knowledge_assistant.constants import KNOWLEDGE_ASSISTANT_SLUG
from app.features.knowledge_assistant.knowledge_assistant_repository import KnowledgeAssistantRepository
from app.features.products import lifecycle

logger = logging.getLogger(__name__)

_ANSWER_WALL_CLOCK = 90.0  # overall cap on producing one streamed answer (per-token cap lives in guarded_stream)
_STRANDED_AFTER_MINUTES = 15
_MAX_PAGES = 200  # generous page bound for PDF/DOCX extraction; the char cap is the real governor
_TIMING_FLOOR_SECONDS = 0.20
_SUGGESTED_SAMPLE_CHARS = 8000  # the capped input sample for the bundled suggested-questions call
_SUGGESTED_MAX = 6  # hard cap on stored suggested questions (owner-curated)


def _sse(event: str, data: dict) -> str:
    """One Server-Sent-Events frame (the public ask stream uses `token` then a terminal `done`)."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _active_texts(items: object) -> list[str]:
    """The active suggested-question texts, for the public surface (askers never see inactive ones)."""
    out: list[str] = []
    for item in items or []:
        if isinstance(item, dict) and item.get("active") and str(item.get("text") or "").strip():
            out.append(str(item["text"]))
    return out


def _owner_questions(items: object) -> list[s.SuggestedQuestion]:
    """The owner-facing suggested questions (with the active flag). Coerces a legacy bare string to an
    active item defensively, though migration 0047 reshapes stored rows to {text, active}."""
    out: list[s.SuggestedQuestion] = []
    for item in items or []:
        if isinstance(item, dict):
            text, active = str(item.get("text") or "").strip(), bool(item.get("active", True))
        else:
            text, active = str(item or "").strip(), True
        if text:
            out.append(s.SuggestedQuestion(text=text, active=active))
    return out

# Fallbacks used only when an app_settings row is missing (operator-tunable there; seeded by migration 0045).
# They must track the CURRENT seeded values, not the original ones: retrieval top_k was raised 6 -> 10 (0072)
# and the distance ceiling 0.55 -> 0.80 -> 0.90 (0054, 0055) because the seeded values under-retrieved real
# facts. A stale fallback would silently re-introduce exactly the recall bug those migrations fixed.
_DEF = {
    "knowledge_question_credits": 2,
    "knowledge_source_credits": 10,
    "knowledge_sources_max": 20,
    "knowledge_total_chars_max": 200_000,
    "knowledge_source_max_bytes": 5_242_880,
    "knowledge_source_max_chars": 50_000,
    "knowledge_paste_max_chars": 50_000,
    "knowledge_chunk_chars": 1500,
    "knowledge_chunk_overlap_chars": 200,
    "knowledge_retrieval_top_k": 10,
    "knowledge_suggested_questions_count": 5,
    "knowledge_question_cap_per_day": 500,
    "knowledge_question_max_chars": 1000,
    "knowledge_history_max_turns": 4,
    "knowledge_password_max_chars": 128,
    "knowledge_room_pass_ttl_hours": 12,
    "knowledge_answer_max_tokens": 700,
    "knowledge_question_row_retention_days": 2,
    "knowledge_suggested_question_max_chars": 160,
}
_DEF_MAX_DISTANCE = 0.90
_PASSWORD_MIN_CHARS = 6


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _int(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _float(value: object, default: float) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


class _AskPrepared:
    """The outcome of `ask_prepare`: either a charged, streaming answer (`ready`, carrying the queue the
    detached task fills) or a calm degraded message (`degraded`, one `done` frame, no charge)."""

    def __init__(
        self,
        kind: str,
        *,
        message: str = "",
        available: bool = False,
        queue: "asyncio.Queue[dict | None] | None" = None,
        task: "asyncio.Task | None" = None,
    ) -> None:
        self.kind = kind
        self.message = message
        self.available = available
        self.queue = queue
        self.task = task

    @classmethod
    def degraded(cls, message: str, *, available: bool = False) -> "_AskPrepared":
        return cls("degraded", message=message, available=available)

    @classmethod
    def ready(cls, *, queue: "asyncio.Queue[dict | None]", task: "asyncio.Task") -> "_AskPrepared":
        return cls("ready", queue=queue, task=task)


def _new_token() -> str:
    return secrets.token_urlsafe(32)


_CHUNK_BOUNDARY_LOOKBACK = 400  # how far back from the size cap a chunk may end to land on a boundary


def _chunk_split_point(segment: str, *, lookback: int) -> int:
    """The offset within `segment` to cut at, preferring (latest first) a paragraph break, then a
    sentence end, then a line break, then a space, within the final `lookback` characters. Returns
    len(segment) (a hard cut) only when the tail has no boundary at all (e.g. one unbroken word)."""
    n = len(segment)
    lo = max(1, n - lookback)
    paragraph = segment.rfind("\n\n", lo)
    if paragraph != -1:
        return paragraph + 2
    for i in range(n - 1, lo - 1, -1):
        if segment[i] in ".!?" and (i + 1 >= n or segment[i + 1] in " \n\t"):
            return i + 1
    line = segment.rfind("\n", lo)
    if line != -1:
        return line + 1
    space = segment.rfind(" ", lo)
    if space != -1:
        return space + 1
    return n


def _chunk_text(text: str, *, chunk_chars: int, overlap: int) -> list[str]:
    """Split prose into overlapping chunks that end on a natural boundary (a paragraph break, else a
    sentence end, else a word boundary) so a chunk rarely ends mid-thought and never mid-word.
    Consecutive chunks overlap by `overlap` characters so a fact spanning a boundary still appears
    whole in at least one chunk."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= chunk_chars:
        return [text]
    overlap = max(0, min(overlap, chunk_chars - 1))
    lookback = min(_CHUNK_BOUNDARY_LOOKBACK, max(1, chunk_chars // 3))
    n = len(text)
    chunks: list[str] = []
    start = 0
    while start < n:
        hard_end = min(start + chunk_chars, n)
        if hard_end >= n:
            piece = text[start:].strip()
            if piece:
                chunks.append(piece)
            break
        cut = _chunk_split_point(text[start:hard_end], lookback=lookback)
        end = start + cut
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        start = max(end - overlap, start + 1)
    return chunks


class KnowledgeAssistantService:
    def __init__(self, repository: KnowledgeAssistantRepository, *, credits: CreditsService) -> None:
        self._repo = repository
        self._credits = credits

    # ── settings ──
    async def _setting_int(self, key: str) -> int:
        return _int(await self._repo.get_setting(key), _DEF[key])

    async def _max_distance(self) -> float:
        return _float(await self._repo.get_setting("knowledge_retrieval_max_distance"), _DEF_MAX_DISTANCE)

    async def _caps_view(self) -> s.CapsView:
        return s.CapsView(
            sources_max=await self._setting_int("knowledge_sources_max"),
            total_chars_max=await self._setting_int("knowledge_total_chars_max"),
            source_max_bytes=await self._setting_int("knowledge_source_max_bytes"),
            source_max_chars=await self._setting_int("knowledge_source_max_chars"),
            paste_max_chars=await self._setting_int("knowledge_paste_max_chars"),
        )

    # ── assistant view ──
    def _share_url(self, token: str) -> str:
        return f"{get_settings().frontend_origin}/ask/{token}"

    async def _assistant_view(self, assistant: KnowledgeAssistant, *, available: bool) -> s.AssistantView:
        return s.AssistantView(
            id=str(assistant.id),
            share_url=self._share_url(assistant.public_token),
            password_set=bool(assistant.password_hash),
            suggested_questions=_owner_questions(assistant.suggested_questions),
            sources_count=assistant.sources_count,
            total_chars=assistant.total_chars,
            available=available,
        )

    async def _costs_view(self) -> s.CostsView:
        """The per-action credit costs, read from app_settings, so the owner page can state them up front."""
        return s.CostsView(
            question_credits=await self._setting_int("knowledge_question_credits"),
            source_credits=await self._setting_int("knowledge_source_credits"),
        )

    # ── product lifecycle gate (this product has its own paths, not products_service.run) ──
    async def _ensure_runnable(self, email: str) -> Product:
        product = await self._repo.get_product(KNOWLEDGE_ASSISTANT_SLUG)
        if product is None or not product.is_active:
            raise ConflictException("This product is not available yet", code=lifecycle.NOT_LIVE_CODE)
        if not lifecycle.is_runnable(product, email=email):
            raise ConflictException("This product is not available yet", code=lifecycle.conflict_code(product))
        return product

    async def _owner_can_serve(self, assistant: KnowledgeAssistant) -> bool:
        """The public link serves only when the OWNER is an active account who may run the product (live for
        all, beta if the owner is allowlisted, or operator) and the assistant has at least one embedded
        source. A deactivated owner's room stops serving (and charging), so a frozen account is never billed
        by a room it can no longer control."""
        product = await self._repo.get_product(KNOWLEDGE_ASSISTANT_SLUG)
        if product is None or not product.is_active:
            return False
        owner = await self._repo.get_user(assistant.user_id)
        if owner is None or not owner.is_active or not lifecycle.is_runnable(product, email=owner.email):
            return False
        return assistant.total_chars > 0

    # ── owner: get-or-create + view ──
    async def get_assistant(self, *, user: User) -> s.AssistantResponse:
        await self._ensure_runnable(user.email)
        assistant = await self._get_or_create(user.id)
        available = await self._owner_can_serve(assistant)
        return s.AssistantResponse(
            assistant=await self._assistant_view(assistant, available=available),
            caps=await self._caps_view(),
            costs=await self._costs_view(),
        )

    async def _get_or_create(self, user_id: uuid.UUID) -> KnowledgeAssistant:
        existing = await self._repo.get_assistant_for_user(user_id)
        if existing is not None:
            return existing
        assistant = KnowledgeAssistant(
            id=uuid.uuid4(),
            user_id=user_id,
            public_token=_new_token(),
            password_hash=None,
            password_version=0,
            suggested_questions=[],
            sources_count=0,
            total_chars=0,
        )
        try:
            await self._repo.add_assistant(assistant)
        except Exception:  # noqa: BLE001 — a concurrent first-request raced us to the unique user_id
            await self._repo.rollback()
            existing = await self._repo.get_assistant_for_user(user_id)
            if existing is None:
                raise
            return existing
        return assistant

    async def list_sources(self, *, user: User) -> s.SourcesListResponse:
        assistant = await self._get_or_create(user.id)
        rows = await self._repo.list_succeeded_sources(assistant.id)
        return s.SourcesListResponse(
            sources=[
                s.SourceItem(
                    id=str(r.id), kind=r.kind, filename=r.filename, chars=r.chars, created_at=r.created_at
                )
                for r in rows
            ]
        )

    # ── owner: add a source (paid embed) ──
    async def add_source(
        self, *, user: User, file: UploadFile | None, text: str | None
    ) -> s.AddSourceResponse:
        await self._ensure_runnable(user.email)
        await self._get_or_create(user.id)  # ensure the row exists (first visit)
        kind, content_text = await self._extract_input(file, text)  # 422 before any lock or charge
        chars = len(content_text)
        price = await self._source_price()

        # FOR UPDATE on the owner row: serialise concurrent adds so the per-account caps cannot race. The
        # cap check, the charge, and the counter reservation all commit under this lock (released at commit);
        # the settle step must not re-increment (it only releases the reservation on failure).
        assistant = await self._repo.lock_assistant_for_user(user.id)
        if assistant is None:  # defensive; _get_or_create guarantees the row
            raise NotFoundException("No assistant")
        await self._enforce_caps(assistant, adding_chars=chars, adding_sources=1)

        source = await self._repo.add_source(
            KnowledgeSource(
                id=uuid.uuid4(),
                assistant_id=assistant.id,
                kind=kind,
                filename=uploads.safe_filename(file.filename) if file is not None else None,
                content_text=content_text,
                content_sha256=hashlib.sha256(content_text.encode("utf-8")).hexdigest(),
                chars=chars,
                status="pending",
                cost_credits=0,
            )
        )
        try:
            tx = await self._credits.spend(
                user.id,
                credits=price,
                product_run_id=None,
                idempotency_key=f"{source.id.hex}:embed:charge",
                product_slug=KNOWLEDGE_ASSISTANT_SLUG,
            )
        except PaymentException:
            await self._repo.rollback()  # discard the flushed pending row; nothing charged, lock released
            raise  # -> 402
        source.credit_transaction_id = tx.id
        source.cost_credits = price
        source.status = "running"
        assistant.sources_count += 1  # reserve the slot under the held lock so a concurrent add sees it
        assistant.total_chars += chars  # reserve the chars
        await self._repo.commit()  # charge + reservation persisted; lock released across the embed call

        status = await asyncio.shield(
            _embed_and_settle(
                source_id=source.id,
                assistant_id=assistant.id,
                user_id=user.id,
                content_text=content_text,
                cost=price,
                chunk_chars=await self._setting_int("knowledge_chunk_chars"),
                overlap=await self._setting_int("knowledge_chunk_overlap_chars"),
                suggested_count=await self._setting_int("knowledge_suggested_questions_count"),
            )
        )
        if status == "refused":
            raise ValidationException(
                "This looks like it contains illegal or abusive content, so it was not added. You were "
                "charged for the check. If you think this is a mistake, use Report a problem and we will "
                "look into it.",
                code="source_refused",
            )
        if status != "succeeded":
            raise ConflictException(
                "This source could not be added just now. Please try again. If you think this was a "
                "mistake, use Report a problem and we will look into it.",
                code="embed_failed",
            )

        assistant = await self._repo.get_assistant_for_user(user.id, fresh=True)
        source = await self._repo.get_source_by_id(source.id)
        available = await self._owner_can_serve(assistant)
        return s.AddSourceResponse(
            source=s.SourceItem(
                id=str(source.id), kind=source.kind, filename=source.filename,
                chars=source.chars, created_at=source.created_at,
            ),
            charged_credits=price,
            assistant=await self._assistant_view(assistant, available=available),
        )

    async def replace_source(
        self, *, user: User, source_id: str, file: UploadFile | None, text: str | None
    ) -> s.AddSourceResponse:
        """Replace one source: remove the old (free) then run the add path for the new content (charged once)."""
        assistant = await self._get_or_create(user.id)
        old = await self._load_owned_source(source_id, assistant.id)
        await self._remove_source_row(assistant, old)
        await self._repo.commit()
        return await self.add_source(user=user, file=file, text=text)

    async def remove_source(self, *, user: User, source_id: str) -> s.AssistantResponse:
        assistant = await self._get_or_create(user.id)
        source = await self._load_owned_source(source_id, assistant.id)
        await self._remove_source_row(assistant, source)
        await self._repo.commit()
        assistant = await self._repo.get_assistant_for_user(user.id, fresh=True)
        return s.AssistantResponse(
            assistant=await self._assistant_view(assistant, available=await self._owner_can_serve(assistant)),
            caps=await self._caps_view(),
            costs=await self._costs_view(),
        )

    async def update_suggested_questions(
        self, *, user: User, questions: list[s.SuggestedQuestionIn]
    ) -> s.SuggestedQuestionsResponse:
        """Owner-curate the suggested questions: replace the whole list (<= 6 after the schema cap).
        Each text is sanitised + de-dashed + length-capped; empty-after-strip items are dropped. Free,
        no LLM. Askers see only the active ones."""
        assistant = await self._get_or_create(user.id)
        max_chars = await self._setting_int("knowledge_suggested_question_max_chars")
        cleaned: list[dict] = []
        for q in questions[:_SUGGESTED_MAX]:
            text = sanitize_voice(sanitize_text(q.text or ""))[:max_chars].strip()
            if text:
                cleaned.append({"text": text, "active": bool(q.active)})
        assistant.suggested_questions = cleaned
        await self._repo.commit()
        return s.SuggestedQuestionsResponse(suggested_questions=_owner_questions(cleaned))

    async def _remove_source_row(self, assistant: KnowledgeAssistant, source: KnowledgeSource) -> None:
        # A source is counted from the moment it is charged (status running) through succeeded; both hold a
        # reservation, so removing either releases it. A failed source was already released.
        if source.status in ("succeeded", "running"):
            assistant.sources_count = max(0, assistant.sources_count - 1)
            assistant.total_chars = max(0, assistant.total_chars - source.chars)
        await self._repo.delete_source(source.id)
        # Emptying the base strands the questions: they describe content the assistant can no longer answer
        # from, so the room would serve chips that can only decline. Clearing them lets the next source seed a
        # fresh set. While a source remains, the list stays owner-curated and is never auto-overwritten.
        if assistant.sources_count == 0:
            assistant.suggested_questions = []

    # ── owner: room password ──
    async def set_password(self, *, user: User, password: str | None) -> s.PasswordResponse:
        assistant = await self._get_or_create(user.id)
        if password is None or password == "":
            assistant.password_hash = None
        else:
            normalized = sanitize_text(password)
            max_chars = await self._setting_int("knowledge_password_max_chars")
            if len(normalized) < _PASSWORD_MIN_CHARS or len(normalized) > max_chars:
                raise ValidationException(
                    f"The password must be between {_PASSWORD_MIN_CHARS} and {max_chars} characters.",
                    code="bad_password",
                )
            assistant.password_hash = hash_secret(normalized)
        assistant.password_version = assistant.password_version + 1  # invalidate every issued room pass
        await self._repo.commit()
        return s.PasswordResponse(password_set=bool(assistant.password_hash))

    async def regenerate_link(self, *, user: User) -> s.RegenerateLinkResponse:
        assistant = await self._get_or_create(user.id)
        assistant.public_token = _new_token()
        await self._repo.commit()
        return s.RegenerateLinkResponse(share_url=self._share_url(assistant.public_token))

    # ── public: room meta / unlock / ask ──
    async def room_meta(self, *, token: str) -> s.RoomMetaResponse:
        started = time.monotonic()
        assistant = await self._resolve(token)
        password_required = bool(assistant.password_hash)
        available = await self._owner_can_serve(assistant)
        # Suggested questions reveal content, so hide them until the room is unlocked; askers see only active.
        suggested = [] if password_required else _active_texts(assistant.suggested_questions)
        await self._floor(started)  # equalise found vs not-found timing (no token enumeration via latency)
        return s.RoomMetaResponse(
            password_required=password_required, available=available, suggested_questions=suggested
        )

    async def unlock(self, *, token: str, password: str) -> s.UnlockResponse:
        started = time.monotonic()
        assistant = await self._resolve(token)
        ok = bool(assistant.password_hash) and verify_secret(sanitize_text(password), assistant.password_hash)
        await self._floor(started)
        if not ok:
            raise NotAuthenticatedException("Wrong password", code="wrong_password")
        ttl = await self._setting_int("knowledge_room_pass_ttl_hours")
        room_pass = create_room_pass(assistant.id, assistant.password_version, ttl_hours=ttl)
        return s.UnlockResponse(
            room_pass=room_pass, suggested_questions=_active_texts(assistant.suggested_questions)
        )

    async def ask_prepare(
        self, *, token: str, question: str, history: list[dict], room_pass: str | None
    ) -> _AskPrepared:
        """All the work that must finish before the answer streams: resolve, room-password gate (raises 401
        room_locked / 404, handled as a normal error before any stream starts), availability + daily cap,
        sanitise, embed the question + retrieve, then charge the OWNER and spawn the detached
        answer-and-settle task. Returns a `ready` result (the asker streams) or a `degraded` result (one
        calm `done` frame, no charge). The charge + the detached task live here so an asker who never reads
        the stream is still settled (the task owns settlement, not the response)."""
        assistant = await self._resolve(token)
        if assistant.password_hash and not self._room_pass_valid(room_pass, assistant):
            raise NotAuthenticatedException("This room is locked", code="room_locked")
        if not await self._owner_can_serve(assistant):
            return _AskPrepared.degraded(answer_prompts.UNAVAILABLE_MESSAGE)

        cap = await self._setting_int("knowledge_question_cap_per_day")
        since = _now() - timedelta(days=1)
        if await self._repo.count_questions_since(assistant.id, since) >= cap:
            return _AskPrepared.degraded(answer_prompts.UNAVAILABLE_MESSAGE)

        clean_question = sanitize_text(question)[: await self._setting_int("knowledge_question_max_chars")]
        if not clean_question:
            raise ValidationException("Type a question.", code="empty_question")
        clean_history = await self._clean_history(history)

        # Embed the question + retrieve (pre-charge; a kill-switch block degrades calmly with no charge).
        try:
            vectors = await guarded_embed(
                [clean_question], feature="knowledge_assistant", call_site="embed_question"
            )
        except LLMBudgetExceeded:
            return _AskPrepared.degraded(answer_prompts.UNAVAILABLE_MESSAGE)
        except Exception as exc:  # noqa: BLE001 — embedding failure before charge: no charge, calm fallback
            logger.warning("question embed failed: %s", exc)
            return _AskPrepared.degraded(answer_prompts.FALLBACK_MESSAGE, available=True)

        top_k = await self._setting_int("knowledge_retrieval_top_k")
        max_distance = await self._max_distance()
        rows = await self._repo.retrieve(assistant.id, vectors[0], top_k=top_k)
        chunks = [content for content, dist in rows if dist <= max_distance]

        # Content-free question row + charge the OWNER.
        price = await self._setting_int("knowledge_question_credits")
        question_row = await self._repo.add_question(
            KnowledgeQuestion(
                id=uuid.uuid4(),
                assistant_id=assistant.id,
                owner_user_id=assistant.user_id,
                status="pending",
                cost_credits=0,
            )
        )
        try:
            tx = await self._credits.spend(
                assistant.user_id,
                credits=price,
                product_run_id=None,
                idempotency_key=f"{question_row.id.hex}:answer:charge",
                product_slug=KNOWLEDGE_ASSISTANT_SLUG,
            )
        except PaymentException:
            question_row.status = "failed"
            question_row.cost_credits = 0
            await self._repo.commit()
            return _AskPrepared.degraded(answer_prompts.UNAVAILABLE_MESSAGE)
        question_row.credit_transaction_id = tx.id
        question_row.cost_credits = price
        question_row.status = "running"
        await self._repo.commit()  # charge persisted; connection released across the answer call

        queue: asyncio.Queue[dict | None] = asyncio.Queue()
        max_tokens = await self._setting_int("knowledge_answer_max_tokens")
        # Detached: the answer is produced + settled regardless of whether the asker reads the stream.
        task = asyncio.create_task(
            _stream_and_settle(
                question_id=question_row.id,
                owner_user_id=assistant.user_id,
                question=clean_question,
                history=clean_history,
                chunks=chunks,
                cost=price,
                max_tokens=max_tokens,
                queue=queue,
            )
        )
        return _AskPrepared.ready(queue=queue, task=task)

    async def stream_answer_frames(self, prepared: _AskPrepared) -> AsyncIterator[str]:
        """Yield the SSE frames for one ask: a degraded result emits a single terminal `done`; a ready
        result drains the answer queue (the detached task fills it), turning each item into a `token` or the
        terminal `done` frame. The task owns settlement, so this generator stopping early never strands a charge."""
        if prepared.kind == "degraded":
            yield _sse("done", {"answer": prepared.message, "available": prepared.available})
            return
        assert prepared.queue is not None
        while True:
            item = await prepared.queue.get()
            if item is None:
                break
            if item.get("type") == "token":
                yield _sse("token", {"delta": item.get("delta", "")})
            else:
                yield _sse("done", {"answer": item.get("answer", ""), "available": item.get("available", True)})

    # ── helpers ──
    async def _resolve(self, token: str) -> KnowledgeAssistant:
        started = time.monotonic()
        assistant = await self._repo.get_assistant_by_token(token)
        if assistant is None:
            await self._floor(started)
            raise NotFoundException("This link is not valid")
        return assistant

    async def _floor(self, started: float) -> None:
        elapsed = time.monotonic() - started
        if elapsed < _TIMING_FLOOR_SECONDS:
            await asyncio.sleep(_TIMING_FLOOR_SECONDS - elapsed)

    def _room_pass_valid(self, room_pass: str | None, assistant: KnowledgeAssistant) -> bool:
        if not room_pass:
            return False
        payload = decode_room_pass(room_pass)
        if not payload:
            return False
        return payload.get("aid") == str(assistant.id) and payload.get("pv") == assistant.password_version

    async def _clean_history(self, history: list[dict]) -> list[dict]:
        max_turns = await self._setting_int("knowledge_history_max_turns")
        q_max = await self._setting_int("knowledge_question_max_chars")
        out: list[dict] = []
        for turn in (history or [])[-max_turns:]:
            role = turn.get("role")
            content = sanitize_text(turn.get("content") or "")[:q_max]
            if role in ("asker", "assistant") and content:
                out.append({"role": role, "content": content})
        return out

    async def _source_price(self) -> int:
        """A flat per-source price, length-blind (0.114.0): the same for a file or pasted text, of any size."""
        return await self._setting_int("knowledge_source_credits")

    async def _extract_input(self, file: UploadFile | None, text: str | None) -> tuple[str, str]:
        """Return (kind, content_text). A file is verified by content (PDF or DOCX); pasted text is the
        fallback. Raises ValidationException (422) before any charge for a bad type / no text / over cap."""
        max_chars = await self._setting_int("knowledge_source_max_chars")
        if file is not None and (file.filename or getattr(file, "size", None)):
            max_bytes = await self._setting_int("knowledge_source_max_bytes")
            try:
                data = await uploads.read_capped(file, max_bytes=max_bytes)
                kind, extracted = await uploads.extract_uploaded_document(
                    data, max_pages=_MAX_PAGES, max_chars=max_chars
                )
            except uploads.UploadError as exc:
                raise ValidationException("This file could not be accepted.", code=str(exc))
            except asyncio.TimeoutError:
                raise ValidationException("This file took too long to read.", code="upload_timeout")
            return kind, extracted
        # pasted text
        paste_max = await self._setting_int("knowledge_paste_max_chars")
        cleaned = sanitize_text(text or "")
        if not cleaned:
            raise ValidationException("Add a document or some text.", code="empty_source")
        if len(cleaned) > paste_max:
            raise ValidationException("This text is longer than the limit.", code="text_too_long")
        return "text", cleaned[:max_chars]

    async def _enforce_caps(
        self, assistant: KnowledgeAssistant, *, adding_chars: int, adding_sources: int
    ) -> None:
        sources_max = await self._setting_int("knowledge_sources_max")
        total_max = await self._setting_int("knowledge_total_chars_max")
        if assistant.sources_count + adding_sources > sources_max:
            raise ConflictException(
                "You have reached the limit for how many sources this assistant can hold.",
                code="source_cap",
            )
        if assistant.total_chars + adding_chars > total_max:
            raise ConflictException(
                "Adding this would exceed the total amount of information this assistant can hold.",
                code="total_chars_cap",
            )

    async def _load_owned_source(self, source_id: str, assistant_id: uuid.UUID) -> KnowledgeSource:
        try:
            sid = uuid.UUID(str(source_id))
        except (ValueError, TypeError):
            raise NotFoundException("No such source")
        source = await self._repo.get_source_for_assistant(sid, assistant_id)
        if source is None:
            raise NotFoundException("No such source")
        return source


# ── module-level settle steps (fresh session; the request connection is freed across the model call) ──
async def _embed_and_settle(
    *,
    source_id: uuid.UUID,
    assistant_id: uuid.UUID,
    user_id: uuid.UUID,
    content_text: str,
    cost: int,
    chunk_chars: int,
    overlap: int,
    suggested_count: int,
) -> str:
    """Screen the source for illegal content, embed its chunks (OpenAI), then store + settle on a fresh
    session. The illegal screen runs AFTER the charge committed (in add_source) and BEFORE any embedding, so
    an illegal source never spends the embedding cost yet STAYS CHARGED (no auto-refund, 0.97.0): refusing it
    free would be a re-upload drain. NO-AUTO-REFUND: a system failure also stays charged. On success,
    regenerate the suggested questions (bundled, best-effort). Returns 'succeeded', 'failed', or 'refused'."""
    status = "failed"
    refused = False
    pieces: list[str] = []
    vectors: list[list[float]] = []
    try:
        with use_request_context(user_id=user_id, session_id=source_id):
            verdict = await classify_source_text(content_text)
        if verdict == "illegal":
            refused = True
            logger.warning("Knowledge source %s refused as illegal content; charge stands", source_id)
        else:
            pieces = _chunk_text(content_text, chunk_chars=chunk_chars, overlap=overlap)
            with use_request_context(user_id=user_id, session_id=source_id):
                vectors = await guarded_embed(pieces, feature="knowledge_assistant", call_site="embed_source")
            if len(vectors) != len(pieces):
                raise RuntimeError("embed count mismatch")
            status = "succeeded"
    except Exception as exc:  # noqa: BLE001 — any failure stays charged (no auto-refund); never a partial store
        logger.warning("Knowledge embed %s failed; charge stands, marking failed: %s", source_id, exc)

    async with async_session_factory() as session:
        repo = KnowledgeAssistantRepository(session)
        source = await repo.get_source_by_id(source_id)
        assistant = await repo.get_assistant_by_id(assistant_id)
        if source is not None:
            if status == "succeeded":
                await repo.add_chunks(
                    [
                        KnowledgeChunk(
                            id=uuid.uuid4(),
                            source_id=source_id,
                            assistant_id=assistant_id,
                            ordinal=i,
                            content=piece,
                            chars=len(piece),
                            embedding=vec,
                        )
                        for i, (piece, vec) in enumerate(zip(pieces, vectors))
                    ]
                )
                source.status = "succeeded"
                source.completed_at = _now()
                # The counters were already reserved under the row lock at charge time; do not re-increment.
                # Seed suggested questions ONLY when none exist yet: the owner's first source, or the first
                # source after the base was emptied (removing the last source clears the list). While a source
                # remains, the list is owner-curated and is never auto-overwritten by a later source.
                if assistant is not None and not (assistant.suggested_questions or []):
                    await session.flush()  # make the newly-succeeded source visible to the sample query
                    sample = await repo.gather_source_text(assistant_id, cap=_SUGGESTED_SAMPLE_CHARS)
                    generated = await generate_suggested_questions(
                        sample, count=min(suggested_count, _SUGGESTED_MAX)
                    )
                    assistant.suggested_questions = [
                        {"text": q, "active": True} for q in generated[:_SUGGESTED_MAX]
                    ]
            else:
                source.status = "failed"  # stays charged (no auto-refund, 0.97.0), whether refused or failed
                source.error = "illegal_content" if refused else "embed_failed"
                source.completed_at = _now()
                if assistant is not None:  # release the source-slot reservation so a retry is possible
                    assistant.sources_count = max(0, assistant.sources_count - 1)
                    assistant.total_chars = max(0, assistant.total_chars - source.chars)
        await session.commit()
    return "refused" if refused else status


async def _stream_and_settle(
    *,
    question_id: uuid.UUID,
    owner_user_id: uuid.UUID,
    question: str,
    history: list[dict],
    chunks: list[str],
    cost: int,
    max_tokens: int,
    queue: "asyncio.Queue[dict | None]",
) -> None:
    """Stream the grounded answer token-by-token into `queue`, then settle the content-free question row on
    a fresh session. Each delta is pushed as a `token` item; the final de-dashed text (or the safe fallback
    on any failure) is pushed as a terminal `done` item, then a `None` sentinel ends the queue. NO-AUTO-REFUND
    (0.97.0): a system failure marks the row failed and STAYS CHARGED (never credit-backs). An honest 'I don't
    know' (no chunks) is a delivered answer and is charged. The question + answer text is never stored. This is
    detached from the request, so it settles correctly even if the asker closes the tab mid-stream."""
    status = "failed"
    parts: list[str] = []
    try:
        async def _consume() -> None:
            with use_request_context(user_id=None, session_id=question_id):
                async for delta in stream_answer(question, history, chunks, max_tokens=max_tokens):
                    if delta:
                        parts.append(delta)
                        await queue.put({"type": "token", "delta": delta})

        await asyncio.wait_for(_consume(), timeout=_ANSWER_WALL_CLOCK)
        full = "".join(parts).strip()
        status = "succeeded" if full else "failed"
    except Exception as exc:  # noqa: BLE001 — any failure stays charged (no auto-refund); never a guessed answer, never a 5xx
        logger.warning("Knowledge answer %s failed; charge stands, marking failed: %s", question_id, exc)

    answer_text = (
        sanitize_voice("".join(parts).strip())
        if status == "succeeded"
        else answer_prompts.FALLBACK_MESSAGE
    )

    async with async_session_factory() as session:
        repo = KnowledgeAssistantRepository(session)
        question_row = await repo.get_question_by_id(question_id)
        if question_row is not None:
            question_row.status = "succeeded" if status == "succeeded" else "failed"
            question_row.completed_at = _now()
        await session.commit()

    await queue.put({"type": "done", "answer": answer_text, "available": True})
    await queue.put(None)


async def sweep() -> None:
    """Boot recovery: resolve any embed or question stranded in pending/running past the cutoff to a terminal
    failed state, then purge the content-free question rows past their short retention. NO-AUTO-REFUND (0.97.0):
    a stranded charged embed/question stays charged; the sweep does not credit-back."""
    cutoff = _now() - timedelta(minutes=_STRANDED_AFTER_MINUTES)
    async with async_session_factory() as session:
        repo = KnowledgeAssistantRepository(session)

        stranded_sources = await repo.list_stranded_sources(older_than=cutoff)
        for source in stranded_sources:
            owner = await repo.get_assistant_by_id(source.assistant_id)
            if owner is not None:  # release the source-slot reservation so a retry is possible
                owner.sources_count = max(0, owner.sources_count - 1)
                owner.total_chars = max(0, owner.total_chars - source.chars)
            await repo.delete_chunks_for_source(source.id)
            source.status = "failed"
            source.error = "stranded"
            source.completed_at = _now()

        stranded_questions = await repo.list_stranded_questions(older_than=cutoff)
        for question in stranded_questions:
            question.status = "failed"
            question.error = "stranded"
            question.completed_at = _now()

        retention_days = _int(
            await repo.get_setting("knowledge_question_row_retention_days"),
            _DEF["knowledge_question_row_retention_days"],
        )
        purged = await repo.purge_question_rows(older_than=_now() - timedelta(days=retention_days))

        await session.flush()
        await session.commit()
        if stranded_sources or stranded_questions or purged:
            logger.info(
                "Knowledge Assistant boot sweep: recovered %d source(s) + %d question(s), purged %d row(s)",
                len(stranded_sources), len(stranded_questions), purged,
            )
