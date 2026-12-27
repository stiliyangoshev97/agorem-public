"""AI Agreements business logic: two plain steps, Scan (paid) then Sign (free), then download or send.

Scan lifecycle mirrors a product run, made cancellation- and crash-safe (upload + read are folded into the
one charged call, so there is no free, un-charged upload state):
  1. Enforce the per-owner daily upload cap, then verify + extract the PDF (a bad / no-text / over-cap file
     is 422 BEFORE any charge; the file is never rendered).
  2. Create a `pending` contract_evaluations row (the frozen source PDF + its hash + the filename).
  3. CHARGE in one short transaction: credits.spend(idempotency_key=f'{id}:0:charge') committed together with
     status='running' (so there is never a charged-but-pending-forever row). Insufficient -> 402, nothing
     charged, the flushed row is rolled back.
  4. EXECUTE + SETTLE inside asyncio.shield on a FRESH session, wall-clock capped. NO-AUTO-REFUND (0.97.0):
     the scan was charged in step 3 and the charge is FINAL on every outcome. A full reading or an honest
     decline (not a contract) -> succeeded + the stored result; a thin/ungroundable reading or a true system
     failure -> failed + a calm fallback, still charged. The settle never credit-backs.
  5. Boot sweep() resolves any scan stranded in pending/running past the cutoff to a terminal failed state
     (no credit-back; the charge stands).

Signing NEVER charges. The owner places his signature ON the contract he scanned; the shared
AgreementsService freezes the canonical bytes + records the placed signature (write-once) and renders a
companion Signature record certificate. Sending emails the executed copy (and the certificate) to recipients
(plain delivery, free, capped). A charged scan is NEVER auto-refunded (the 0.97.0 drain-protection principle):
once charged it stays charged on every outcome, including a system failure; the only reversal is a manual
operator grant via Report a problem. Only a pre-charge refusal (a bad upload, insufficient credits) is uncharged.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import io
import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import UploadFile

from app.agents.contract_review.graph import contract_review_graph
from app.config import get_settings
from app.core import uploads
from app.core.exceptions import (
    ConflictException,
    NotFoundException,
    PaymentException,
    ValidationException,
)
from app.core.request_context import use_request_context
from app.core.sanitize import sanitize_text
from app.db.models.contract_evaluation import ContractEvaluation
from app.db.models.product import Product
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.agreements.agreements_schemas import SignResponse
from app.features.agreements.agreements_service import AgreementsService
from app.features.ai_agreements import ai_agreements_schemas as s
from app.features.ai_agreements.ai_agreements_repository import AiAgreementsRepository
from app.features.ai_agreements.constants import UNDERSTAND_AND_SIGN_SLUG
from app.features.products import lifecycle
from app.features.credits.credits_service import CreditsService

logger = logging.getLogger(__name__)

_GRAPH_TIMEOUT = 300.0          # overall cap for the four-call evaluation (api/prod: streaming, fast)
# Subscription mode (local dev) runs every model call through the non-streaming claude CLI subprocess, so
# the four-call graph is far slower than the streamed API path; give it a much larger overall cap so a real
# contract is not killed mid-evaluation while testing locally. Production (api mode) is unchanged.
_SUBSCRIPTION_GRAPH_TIMEOUT = 720.0
_STRANDED_AFTER_MINUTES = 15
_DEFAULT_PAGE_SIZE = 5          # the 'your readings' / 'your documents' lists page a handful at a time
_DEFAULT_PRICE = 50  # falls back to the live aiagreements_evaluate_credits setting (50 since migration 0049)
_DEFAULT_MAX_BYTES = 5_242_880
_DEFAULT_MAX_PAGES = 50
_DEFAULT_DOC_MAX_CHARS = 30_000
_DEFAULT_UPLOAD_DAILY_MAX = 40           # bounds parse/scan abuse per owner/day (a real owner never meets it)
_DEFAULT_UPLOAD_RETENTION_DAYS = 7
_DEFAULT_SIGNATURE_PNG_MAX_BYTES = 262_144
_DEFAULT_PLACEMENTS_MAX = 10
_DEFAULT_PLACEMENT_MIN = 0.01
_DEFAULT_SEND_RECIPIENTS_MAX = 10
_DEFAULT_ANNOTATIONS_MAX = 12            # max free-text notes the signer may place per signature
_DEFAULT_ANNOTATION_TEXT_MAX = 120      # max characters per note
_SIGNATURE_PNG_MAX_DIM = 4000            # a generous pixel cap; signature_pad emits well under this

_FALLBACK_HEADLINE = "We could not read this document confidently."
_FALLBACK_SUMMARY = (
    "This reading did not complete. You can try again, or bring a clearer copy of the document. If you "
    "think this was a mistake, use Report a problem and we will look into it."
)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _graph_timeout() -> float:
    return _SUBSCRIPTION_GRAPH_TIMEOUT if get_settings().claude_auth_mode == "subscription" else _GRAPH_TIMEOUT


def _int_setting(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _float_setting(value: object, default: float) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _count_pages_sync(pdf_bytes: bytes) -> int:
    from pypdf import PdfReader

    return len(PdfReader(io.BytesIO(pdf_bytes)).pages)


async def _page_count(pdf_bytes: bytes) -> int:
    """Page count of the frozen source PDF (to bound placement pages), off the loop under a wall-clock cap."""
    try:
        return await asyncio.wait_for(asyncio.to_thread(_count_pages_sync, pdf_bytes), timeout=15.0)
    except Exception:  # noqa: BLE001 — the bytes already parsed at scan; be permissive, the stamper is bounded
        return 0


def _fallback_result() -> dict:
    from app.agents.contract_review import prompts, rubric

    return {
        "declined": False,
        "headline": _FALLBACK_HEADLINE,
        "plain_summary": _FALLBACK_SUMMARY,
        "detected_type": None,
        "overall_band": None,
        "axes": [],
        "components": [],
        "watch_outs": [],
        "missing_or_worth_adding": [],
        "questions_to_ask": [],
        "not_legal_advice": prompts.NOT_LEGAL_ADVICE,
        "rubric_version": rubric.RUBRIC_VERSION,
    }


class AiAgreementsService:
    def __init__(
        self,
        repository: AiAgreementsRepository,
        *,
        credits: CreditsService,
        agreements: AgreementsService,
    ) -> None:
        self._repo = repository
        self._credits = credits
        self._agreements = agreements

    # ── settings ──
    async def _price(self) -> int:
        return _int_setting(await self._repo.get_setting("aiagreements_evaluate_credits"), _DEFAULT_PRICE)

    async def _upload_caps(self) -> tuple[int, int, int]:
        max_bytes = _int_setting(await self._repo.get_setting("aiagreements_upload_max_bytes"), _DEFAULT_MAX_BYTES)
        max_pages = _int_setting(await self._repo.get_setting("aiagreements_upload_max_pages"), _DEFAULT_MAX_PAGES)
        max_chars = _int_setting(await self._repo.get_setting("aiagreements_doc_max_chars"), _DEFAULT_DOC_MAX_CHARS)
        return max_bytes, max_pages, max_chars

    # ── step 1: scan (upload folded into one charged call) ──
    async def scan(self, *, user: User, file: UploadFile) -> s.ScanResponse:
        product = await self._ensure_runnable(user)  # lifecycle gate (this product has its own run path)
        await self._enforce_upload_cap(user.id)  # before any read
        max_bytes, max_pages, max_chars = await self._upload_caps()
        try:
            data = await uploads.read_capped(file, max_bytes=max_bytes)
            page_count = await uploads.verify_pdf(data, max_pages=max_pages)
            document_text = await uploads.extract_pdf_text(data, max_pages=max_pages, max_chars=max_chars)
        except uploads.UploadError as exc:
            raise ValidationException("This file could not be accepted.", code=str(exc))
        except asyncio.TimeoutError:
            raise ValidationException("This file took too long to read.", code="upload_timeout")

        filename = uploads.safe_filename(file.filename)
        price = await self._price()

        evaluation = await self._repo.add(
            ContractEvaluation(
                id=uuid.uuid4(),
                user_id=user.id,
                source="upload",
                filename=filename,
                source_pdf=data,
                source_sha256=_sha256_bytes(data),
                status="pending",
                cost_credits=0,
                product_id=product.id,                 # real link to the catalogue row (0041)
                product_slug=UNDERSTAND_AND_SIGN_SLUG,  # stable snapshot, survives a rename/delete
            )
        )
        try:
            tx = await self._credits.spend(
                user.id, credits=price, product_run_id=None, idempotency_key=f"{evaluation.id.hex}:0:charge",
                product_slug=UNDERSTAND_AND_SIGN_SLUG,
            )
        except PaymentException:
            await self._repo.rollback()  # discard the flushed pending row + its bytes; nothing charged
            raise  # -> 402 insufficient_credits
        evaluation.credit_transaction_id = tx.id
        evaluation.cost_credits = price
        evaluation.status = "running"
        await self._repo.commit()

        status, result_payload = await asyncio.shield(
            _execute_and_settle(
                evaluation_id=evaluation.id, user_id=user.id, document_text=document_text,
            )
        )
        return s.ScanResponse(
            evaluation_id=str(evaluation.id),
            status=status,
            filename=filename,
            page_count=page_count,
            result=result_payload,
        )

    async def _ensure_runnable(self, user: User) -> Product:
        """Block a scan when the product is not runnable for this caller, and return its catalogue row.
        The gate is identity-based (operator runs any status; a non-operator runs `live`, or `beta` when
        allowlisted), refusing a coming_soon / beta-non-tester (409 product_not_live) or maintenance (409
        product_maintenance) or retired product BEFORE any upload work, extract, or charge. This product
        has its own run path and does not pass through products_service.run, so the gate is enforced here
        too (mirroring lifecycle.is_runnable)."""
        product = await self._repo.get_product(UNDERSTAND_AND_SIGN_SLUG)
        if product is None or not product.is_active:
            raise ConflictException("This product is not available yet", code=lifecycle.NOT_LIVE_CODE)
        if not lifecycle.is_runnable(product, email=user.email):
            raise ConflictException("This product is not available yet", code=lifecycle.conflict_code(product))
        return product

    async def _enforce_upload_cap(self, user_id: uuid.UUID) -> None:
        cap = _int_setting(await self._repo.get_setting("aiagreements_upload_daily_max"), _DEFAULT_UPLOAD_DAILY_MAX)
        since = _now() - timedelta(days=1)
        if await self._repo.count_uploads_since(user_id, since) >= cap:
            raise ValidationException("You have reached the daily limit for uploads.", code="upload_cap")

    # ── re-display (free, paged) ──
    async def list_evaluations(
        self, *, user_id: uuid.UUID, limit: int = _DEFAULT_PAGE_SIZE, offset: int = 0
    ) -> s.EvaluationsListResponse:
        rows = await self._repo.list_succeeded_for_user(user_id, limit=limit + 1, offset=offset)
        has_more = len(rows) > limit
        rows = rows[:limit]
        signed = await self._agreements.signed_evaluation_ids(issuer_user_id=user_id)
        return s.EvaluationsListResponse(
            evaluations=[
                s.EvaluationSummary(
                    id=str(r.id),
                    filename=r.filename,
                    detected_type=r.detected_type,
                    overall_band=r.overall_band,
                    signed=r.id in signed,
                    created_at=r.created_at,
                )
                for r in rows
            ],
            has_more=has_more,
        )

    async def get_evaluation(self, *, user_id: uuid.UUID, evaluation_id: str) -> s.EvaluationDetailResponse:
        evaluation = await self._load_owned(evaluation_id, user_id)
        if evaluation.status != "succeeded" or not evaluation.result:
            raise NotFoundException("No such evaluation")
        signed = await self._agreements.signed_evaluation_ids(issuer_user_id=user_id)
        can_sign = (
            bool(evaluation.source_pdf)
            and not bool(evaluation.result.get("declined"))
            and evaluation.id not in signed  # a signed contract is final; the UI offers download/send, not re-sign
        )
        return s.EvaluationDetailResponse(
            evaluation=evaluation.result, can_sign=can_sign, sign_caps=await self._sign_caps()
        )

    async def _sign_caps(self) -> s.SignCaps:
        """The same operator settings `_validate_placements` / `_validate_annotations` enforce, served to the
        signing UI so it can stop the signer at the limit instead of failing the submit."""
        return s.SignCaps(
            placements_max=_int_setting(
                await self._repo.get_setting("aiagreements_placements_max"), _DEFAULT_PLACEMENTS_MAX
            ),
            annotations_max=_int_setting(
                await self._repo.get_setting("aiagreements_annotations_max"), _DEFAULT_ANNOTATIONS_MAX
            ),
            annotation_text_max=_int_setting(
                await self._repo.get_setting("aiagreements_annotation_text_max"), _DEFAULT_ANNOTATION_TEXT_MAX
            ),
        )

    async def get_source_pdf(self, *, user_id: uuid.UUID, evaluation_id: str) -> bytes:
        """The owner's source PDF, to render in the browser for reading + signing."""
        evaluation = await self._load_owned(evaluation_id, user_id)
        if evaluation.status != "succeeded" or not evaluation.source_pdf:
            raise NotFoundException("No such document")
        return bytes(evaluation.source_pdf)

    # ── step 2: sign (a real signature placed on the document; free) ──
    async def sign(
        self, *, user: User, evaluation_id: str, data: s.SignRequest, ip: str | None, user_agent: str | None
    ) -> SignResponse:
        evaluation = await self._load_owned(evaluation_id, user.id)
        if evaluation.status != "succeeded" or not evaluation.source_pdf:
            raise NotFoundException("No such document")

        source_pdf = bytes(evaluation.source_pdf)
        page_count = await _page_count(source_pdf)
        if page_count <= 0:
            raise ValidationException("This document could not be read for signing.", code="unreadable_document")
        signature_png = await self._validate_signature_png(data.signature_png)
        placements = await self._validate_placements(data.placements, page_count_bound=page_count)
        annotations = await self._validate_annotations(data.annotations, page_count_bound=page_count)

        return await self._agreements.sign_scanned_document(
            issuer_user_id=user.id,
            signer_email=user.email,
            signer_name=data.signer_name,
            title=evaluation.filename or "Agreement",
            evaluation_id=evaluation.id,
            source_pdf=source_pdf,
            placements=placements,
            signature_png=signature_png,
            annotations=annotations,
            ip=ip,
            user_agent=user_agent,
        )

    async def _validate_signature_png(self, signature_png_b64: str) -> bytes:
        max_bytes = _int_setting(
            await self._repo.get_setting("aiagreements_signature_png_max_bytes"), _DEFAULT_SIGNATURE_PNG_MAX_BYTES
        )
        try:
            raw = base64.b64decode(signature_png_b64, validate=True)
        except (binascii.Error, ValueError):
            raise ValidationException("The signature image is not valid.", code="bad_signature_image")
        if not raw or len(raw) > max_bytes:
            raise ValidationException("The signature image is too large.", code="signature_too_large")
        try:
            from PIL import Image

            with Image.open(io.BytesIO(raw)) as img:
                if img.format != "PNG":
                    raise ValidationException("The signature image must be a PNG.", code="bad_signature_image")
                width, height = img.size
                img.load()  # force a full decode now, so a truncated/malformed PNG fails here (a clean
                #              422), never later when reportlab stamps it into the immutable signed PDF.
        except ValidationException:
            raise
        except Exception:  # noqa: BLE001 — any decode failure is a bad image
            raise ValidationException("The signature image is not valid.", code="bad_signature_image")
        if width < 1 or height < 1 or width > _SIGNATURE_PNG_MAX_DIM or height > _SIGNATURE_PNG_MAX_DIM:
            raise ValidationException("The signature image is the wrong size.", code="bad_signature_image")
        return raw

    async def _validate_placements(
        self, placements: list[s.Placement], *, page_count_bound: int | None
    ) -> list[dict]:
        max_count = _int_setting(await self._repo.get_setting("aiagreements_placements_max"), _DEFAULT_PLACEMENTS_MAX)
        min_size = _float_setting(await self._repo.get_setting("aiagreements_placement_min"), _DEFAULT_PLACEMENT_MIN)
        if not placements:
            raise ValidationException("Place your signature on the document.", code="no_placement")
        if len(placements) > max_count:
            raise ValidationException("Too many signature marks.", code="too_many_placements")
        out: list[dict] = []
        for p in placements:
            if p.w < min_size or p.h < min_size:
                raise ValidationException("A signature mark is too small.", code="placement_too_small")
            if page_count_bound and not (0 <= p.page < page_count_bound):
                raise ValidationException("A signature mark is off the document.", code="placement_off_page")
            out.append({"page": p.page, "x": p.x, "y": p.y, "w": p.w, "h": p.h})
        return out

    async def _validate_annotations(
        self, annotations: list[s.Annotation], *, page_count_bound: int
    ) -> list[dict]:
        """The signer's own free-text notes: optional, capped in count + length, sanitised as untrusted
        input (never auto-filled by the app), each placed within the document. Returns [] when there are
        none. The text is the signer's data (like a clause excerpt), so it is sanitised but never de-dashed."""
        if not annotations:
            return []
        max_count = _int_setting(await self._repo.get_setting("aiagreements_annotations_max"), _DEFAULT_ANNOTATIONS_MAX)
        text_max = _int_setting(
            await self._repo.get_setting("aiagreements_annotation_text_max"), _DEFAULT_ANNOTATION_TEXT_MAX
        )
        min_size = _float_setting(await self._repo.get_setting("aiagreements_placement_min"), _DEFAULT_PLACEMENT_MIN)
        if len(annotations) > max_count:
            raise ValidationException("Too many notes.", code="too_many_annotations")
        out: list[dict] = []
        for a in annotations:
            text = sanitize_text(a.text)
            if not text:
                raise ValidationException("A note cannot be empty.", code="empty_annotation")
            if len(text) > text_max:
                raise ValidationException("A note is too long.", code="annotation_too_long")
            if a.w < min_size or a.h < min_size:
                raise ValidationException("A note is too small.", code="annotation_too_small")
            if not (0 <= a.page < page_count_bound):
                raise ValidationException("A note is off the document.", code="annotation_off_page")
            out.append({"text": text, "page": a.page, "x": a.x, "y": a.y, "w": a.w, "h": a.h})
        return out

    # ── send (deliver the executed copy; free, capped) ──
    async def send(self, *, user: User, agreement_id: uuid.UUID, recipient_emails: list[str]) -> s.SendResponse:
        cap = _int_setting(
            await self._repo.get_setting("aiagreements_send_recipients_max"), _DEFAULT_SEND_RECIPIENTS_MAX
        )
        recipients = list(dict.fromkeys(e.strip().lower() for e in recipient_emails if e and e.strip()))
        if not recipients:
            raise ValidationException("Add at least one recipient.", code="recipient_required")
        if len(recipients) > cap:
            raise ValidationException("Too many recipients.", code="too_many_recipients")
        sent = await self._agreements.deliver_to(
            agreement_id=agreement_id, user_id=user.id, recipients=recipients
        )
        return s.SendResponse(sent=sent)

    # ── documents (the quiet 'your documents' list; owner-signed, paged) ──
    async def list_documents(
        self, *, user_id: uuid.UUID, limit: int = _DEFAULT_PAGE_SIZE, offset: int = 0
    ) -> s.DocumentsListResponse:
        rows = await self._agreements.list_signed_for_user(user_id=user_id, limit=limit + 1, offset=offset)
        has_more = len(rows) > limit
        rows = rows[:limit]
        return s.DocumentsListResponse(
            documents=[
                s.DocumentItem(
                    agreement_id=a.id, filename=a.title, signed_at=a.signed_at,
                    download_url=a.download_url, sent=a.sent, sent_at=a.sent_at, sent_to=a.sent_to,
                    signature_record=a.signature_record,
                )
                for a in rows
            ],
            has_more=has_more,
        )

    # ── helpers ──
    async def _load_owned(self, evaluation_id: str | None, user_id: uuid.UUID) -> ContractEvaluation:
        try:
            eid = uuid.UUID(str(evaluation_id))
        except (ValueError, TypeError):
            raise NotFoundException("No such evaluation")
        evaluation = await self._repo.get_for_user(eid, user_id)
        if evaluation is None:
            raise NotFoundException("No such evaluation")  # cross-user -> 404, no enumeration
        return evaluation


async def _execute_and_settle(
    *, evaluation_id: uuid.UUID, user_id: uuid.UUID, document_text: str
) -> tuple[str, dict]:
    """Run the graph under an overall cap, then settle on a FRESH session. Shielded by the caller, so a
    request cancellation never strands the row. NO-AUTO-REFUND (0.97.0): the scan was charged up front and
    the charge is FINAL on every outcome; the settle only persists the result/status and NEVER credit-backs.
    A full reading or an honest decline -> succeeded; a thin/ungroundable ContractReviewError or a true system
    failure (timeout, kill-switch, transport error, empty result) -> failed + the honest fallback, still
    charged. Returns (status, result_payload) for the response."""
    status = "failed"
    result_payload: dict | None = None
    declined = False
    detected = band = None
    balance_score: int | None = None
    error: str | None = "evaluation_failed"
    try:
        with use_request_context(user_id=user_id, session_id=evaluation_id):
            state = await asyncio.wait_for(
                contract_review_graph.ainvoke({"document_text": document_text}),
                timeout=_graph_timeout(),
            )
        result_payload = state.get("result")
        if not result_payload:
            raise RuntimeError("empty_result")
        declined = bool(result_payload.get("declined"))
        detected = state.get("detected_type")
        band = state.get("overall_band")
        balance_score = state.get("balance_score")
        status, error = "succeeded", None
    except Exception as exc:  # noqa: BLE001 — any failure credit-backs; never a guessed review
        logger.warning("Contract scan %s failed; charge stands, marking failed: %s", evaluation_id, exc)

    # No-auto-refund (0.97.0): the scan was charged at scan time and the charge is final on every outcome.
    # The settle only persists the result/status and never credit-backs; cost_credits is left at the charged
    # price even on failure (the charge stands; the owner uses Report a problem for a manual operator grant).
    async with async_session_factory() as session:
        repo = AiAgreementsRepository(session)
        evaluation = await repo.get_by_id(evaluation_id)
        if evaluation is not None:
            if status == "succeeded" and not declined:
                evaluation.status = "succeeded"
                evaluation.result = result_payload
                evaluation.detected_type = detected
                evaluation.overall_band = band
                evaluation.balance_score = balance_score
                evaluation.rubric_version = (result_payload or {}).get("rubric_version")
            elif declined:
                evaluation.status = "succeeded"  # a delivered, re-displayable answer: an honest "not a contract", charged like any reading
                evaluation.result = result_payload
                evaluation.detected_type = detected or "not_a_contract"
                evaluation.error = None
            else:
                evaluation.status = "failed"  # the read started but produced no usable result; still charged
                evaluation.result = _fallback_result()
                evaluation.error = error or "evaluation_failed"
            evaluation.completed_at = _now()
        await session.commit()

    if status == "succeeded":
        return "succeeded", (result_payload or _fallback_result())
    return "failed", _fallback_result()


async def sweep() -> None:
    """Boot recovery: resolve any scan stranded in pending/running past the cap to a terminal failed state,
    then purge any abandoned upload (a defensive backstop; the folded scan no longer leaves un-charged pending
    uploads). NO-AUTO-REFUND (0.97.0): a stranded charged scan stays charged; the sweep does not credit-back."""
    cutoff = _now() - timedelta(minutes=_STRANDED_AFTER_MINUTES)
    async with async_session_factory() as session:
        repo = AiAgreementsRepository(session)

        stranded = await repo.list_stranded(older_than=cutoff)
        for evaluation in stranded:
            evaluation.status = "failed"
            evaluation.error = "stranded"
            evaluation.completed_at = _now()

        retention_days = _int_setting(
            await repo.get_setting("aiagreements_upload_retention_days"), _DEFAULT_UPLOAD_RETENTION_DAYS
        )
        purged = await repo.delete_abandoned_uploads(older_than=_now() - timedelta(days=retention_days))

        await session.flush()
        await session.commit()
        if stranded or purged:
            logger.info(
                "AI Agreements boot sweep: recovered %d stranded scan(s), purged %d abandoned upload(s)",
                len(stranded), purged,
            )
