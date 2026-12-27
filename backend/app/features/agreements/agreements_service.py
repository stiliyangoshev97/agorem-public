"""Agreements business logic: operator issue, the AI Agreements placed-signature sign, void, view-by-token, counterparty token-sign, PDF.

Trust + evidence invariants (see SPEC Feature: Agreements & E-Signing + AI Agreements):
  * Immutability: the canonical artifact is frozen at issue and never changes. For an html-source
    document the frozen, hashed thing is title + document_html (document_sha256); for an upload-source
    document it is the stored PDF bytes (canonical_pdf_sha256). Signing RE-HASHES the stored bytes and
    asserts equality before writing the immutable signature row.
  * One engine, byte-identical operator path: issue() keeps its 4-arg signature and defaults
    required_signers=1, source='html', issuer_user_id=None, emails the link immediately. html rows keep
    the legacy behavior exactly (no PDF rendered at issue; the executed PDF renders on demand from the
    frozen html), so smoke_agreements stays green. Only upload rows carry canonical PDF bytes.
  * Up to two role-derived signatures: owner = the issuer (signs from his authenticated session, the AI
    Agreements product path), counterparty = recipient_email (signs via the emailed token). required_signers=2 is
    owner-first; a counterparty attempt before the owner is refused (409 owner_must_sign_first). The
    counterparty email-mismatch 403 is preserved verbatim.
  * Token: raw token is `<agreement_id>.<secret>` (the id selects the row, the 256-bit secret is
    bcrypt-verified). Lookups are timing-equalised with a dummy bcrypt on a miss.
  * First-wins: the status transition is performed under a row lock (SELECT ... FOR UPDATE); the
    composite UNIQUE(agreement_id, signer_role) is the final guard against a double signature.
  * Never un-sign: the legal act (status flip + signature row) is committed FIRST; the PDF render +
    executed-copy emails run after the commit, best-effort. A PDF/email failure never rolls back a sign.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import html as html_lib
import logging
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.agents.hard_rules import dedash
from app.config import get_settings
from app.core import pdf as pdf_client
from app.core.exceptions import ConflictException, ForbiddenException, NotFoundException, ValidationException
from app.core.sanitize import sanitize_agreement_html, sanitize_text
from app.core.security import hash_secret, verify_secret
from app.db.models.agreement import (
    PARTIALLY_SIGNED,
    ROLE_COUNTERPARTY,
    ROLE_OWNER,
    SENT,
    SIGNED,
    SOURCE_HTML,
    SOURCE_UPLOAD,
    VOID,
    Agreement,
    AgreementSignature,
)
from app.features.agreements import agreements_emails
from app.features.agreements.agreements_repository import AgreementsRepository
from app.features.agreements.agreements_schemas import (
    AccountAgreement,
    AgreementView,
    IssueResult,
    SignatureRecord,
    SignResponse,
)

logger = logging.getLogger(__name__)

_TIMING_FLOOR_SECONDS = 0.20
# Precomputed once: a throwaway hash so the "no such agreement / no token" branch still pays the bcrypt
# cost (no timing oracle for token/agreement existence).
_DUMMY_HASH = hash_secret("timing-equaliser")
_CREAM = "#F4EEE0"
_INK = "#1C1813"
_MUTED = "#8A8275"
# The fixed simple-electronic-signature line, shown both in the in-app Signature record and the legacy
# operator HTML footer. Dash-free, plain (the voice rules apply to client-facing copy).
_EIDAS_NOTE = (
    "Simple electronic signature (eIDAS), recorded with a verified email, a timestamp, and the exact "
    "document version it was signed against. It is a record of the signing."
)
# The eIDAS evidence card: a calm, labelled record (the brand's grounding spine applied to print). WeasyPrint
# safe (block + inline-block only, no flexbox/grid). Used by the legacy operator html-source footer; the
# upload-source signed PDF no longer carries an evidence page (the record is shown in-app, 2026-06-20).
_EVIDENCE_CSS = (
    ".evidence{max-width:150mm}"
    ".ev-eyebrow{font-size:10px;letter-spacing:0.18em;text-transform:uppercase;color:" + _MUTED + ";margin:0 0 16px}"
    ".ev-rule{display:inline-block;width:22px;height:1px;background:rgba(28,24,19,0.28);vertical-align:middle;margin-right:11px}"
    ".ev-title{font-family:Georgia,'Cormorant Garamond',serif;font-size:24px;color:" + _INK + ";margin:0}"
    ".ev-hr{border-top:1px solid rgba(28,24,19,0.12);margin:18px 0}"
    ".ev-field{margin:0 0 13px}"
    ".ev-label{font-size:10px;letter-spacing:0.12em;text-transform:uppercase;color:" + _MUTED + ";margin:0 0 3px}"
    ".ev-value{font-size:13px;color:" + _INK + ";margin:0}"
    ".ev-sub{font-size:12px;color:" + _MUTED + ";margin:1px 0 0}"
    ".ev-mono{font-family:'SF Mono','DejaVu Sans Mono',Consolas,monospace;font-size:11px;color:"
    + _MUTED + ";letter-spacing:0.04em;margin:0;word-break:break-all}"
    ".ev-note{font-size:11px;line-height:1.5;color:" + _MUTED + ";margin:16px 0 0}"
)

# The standalone Signature record certificate frames the evidence as an Agorem-issued document: the wordmark
# letterhead at the top and a quiet provenance line at the foot, so it reads as a finished record rather than
# a fragment floating on an empty page. The wordmark is the same clean SVG the diagnostic report uses; it is
# read once at import and inlined as a data URI so the render needs no network or file access.
_WORDMARK_DATA_URI = "data:image/svg+xml;base64," + base64.b64encode(
    (Path(__file__).parent / "agorem_wordmark.svg").read_bytes()
).decode("ascii")
_CERT_FOOTER = "Issued by Agorem. agorem.app."


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _normalise_email(raw: str) -> str:
    return (raw or "").strip().lower()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _document_hash(title: str, document_html: str) -> str:
    """Hash everything the signer is shown (title + body) so the eIDAS evidence binds the whole document."""
    return _sha256(f"{title}\n\n{document_html}")


def _dedash_text_nodes(html: str) -> str:
    """De-dash only the visible text of sanitised HTML, never tag/attribute values (e.g. href URLs)."""
    parts = re.split(r"(<[^>]*>)", html)
    return "".join(part if index % 2 else dedash(part) for index, part in enumerate(parts))


def _download_url(agreement_id: uuid.UUID) -> str:
    return f"/api/agreements/{agreement_id}/pdf"


class AgreementsService:
    def __init__(self, repository: AgreementsRepository) -> None:
        self._repo = repository
        self._settings = get_settings()

    async def _floor(self, started: float) -> None:
        elapsed = time.monotonic() - started
        if elapsed < _TIMING_FLOOR_SECONDS:
            await asyncio.sleep(_TIMING_FLOOR_SECONDS - elapsed)

    # ── issue (operator back-office action; byte-identical to the shipped single-signature path) ──
    async def issue(
        self,
        *,
        title: str,
        body_html: str,
        recipient_email: str,
        user_id: uuid.UUID | None = None,
    ) -> IssueResult:
        """Operator path: freeze an html document, mint a token, commit, email the link (counterparty signs)."""
        agreement, raw_token = await self._create_html_agreement(
            title=title,
            body_html=body_html,
            recipient_email=recipient_email,
            recipient_user_id=user_id,
            issuer_user_id=None,
            required_signers=1,
        )
        await self._send_sign_link(agreement, raw_token)
        return IssueResult(id=str(agreement.id), status=agreement.status, sign_url=self._sign_url(raw_token))

    # ── AI Agreements product: the owner places his signature ON the scanned contract (no token) ──
    async def sign_scanned_document(
        self,
        *,
        issuer_user_id: uuid.UUID,
        signer_email: str,
        signer_name: str,
        title: str,
        evaluation_id: uuid.UUID,
        source_pdf: bytes,
        placements: list[dict],
        signature_png: bytes,
        ip: str | None,
        user_agent: str | None,
        annotations: list[dict] | None = None,
    ) -> SignResponse:
        """Create a self-contained signed agreement from the owner's scanned contract and record his
        placed signature on it, plus any free-text notes he typed and placed. Idempotent per evaluation: a
        second sign returns the existing signed document. The canonical bytes are copied from the scan and
        frozen, so the signed document is immutable and independent of the evaluation's retention/purge."""
        if not source_pdf:
            raise ValidationException("A document is required to sign")
        existing = await self._repo.get_agreement_for_evaluation(evaluation_id, issuer_user_id)
        if existing is not None and existing.status == SIGNED:
            return SignResponse(
                status="signed", download_url=_download_url(existing.id), agreement_id=str(existing.id)
            )

        canonical_hash = _sha256_bytes(source_pdf)
        agreement = existing
        if agreement is None:
            agreement = Agreement(
                user_id=issuer_user_id,  # the owner signs his own document (signer == issuer)
                issuer_user_id=issuer_user_id,
                recipient_email=_normalise_email(signer_email),
                title=sanitize_text(dedash(title)) or "Agreement",
                source=SOURCE_UPLOAD,
                required_signers=1,
                document_html=None,
                document_sha256=canonical_hash,  # NOT NULL; the live anchor is canonical_pdf_sha256
                source_pdf=source_pdf,
                canonical_pdf_sha256=canonical_hash,
                evaluation_id=evaluation_id,
                status=SENT,
                # sent_at is left null at sign: it marks when the EXECUTED COPY is emailed (the one-time
                # send action), not the sign itself. Nothing has been emailed to anyone at this point.
            )
            await self._repo.add(agreement)
            await self._repo.commit()  # a durable row to lock + sign

        locked = await self._repo.lock_by_id(agreement.id)  # FOR UPDATE: serialise the status flip
        if locked is None:
            raise NotFoundException("No such document")
        self._assert_signable(locked)
        await self._record_signature(
            locked, role=ROLE_OWNER, signer_user_id=issuer_user_id, signer_email=signer_email,
            signer_name=signer_name, ip=ip, user_agent=user_agent,
            placements=placements, signature_png=signature_png, annotations=annotations or [],
        )
        await self._repo.commit()  # the legal act is now durable; nothing below may un-sign it
        await self._deliver_executed_copy(locked)
        return SignResponse(status="signed", download_url=_download_url(locked.id), agreement_id=str(locked.id))

    # ── void (issuer/operator action; draft/sent/partially_signed only) ──
    async def void(self, *, agreement_id: uuid.UUID) -> str:
        agreement = await self._repo.lock_by_id(agreement_id)
        if agreement is None:
            raise NotFoundException("No such agreement")
        if agreement.status not in ("draft", SENT, PARTIALLY_SIGNED):
            raise ConflictException("This agreement can no longer be voided")  # signed is terminal
        agreement.status = VOID
        await self._repo.commit()
        return agreement.status

    # ── view (public-by-token) ──
    async def view(self, *, token: str) -> AgreementView:
        started = time.monotonic()
        try:
            agreement = await self._resolve(token, lock=False)
            if agreement.status == VOID:
                return AgreementView(status="void")
            if agreement.status == SIGNED:
                return AgreementView(
                    status="signed",
                    recipient_email=agreement.recipient_email,
                    title=agreement.title,
                    document_html=agreement.document_html,
                    source=agreement.source,
                    signed_at=agreement.signed_at,
                    download_url=_download_url(agreement.id),
                )
            if self._is_expired(agreement):
                return AgreementView(status="expired")
            # sent OR partially_signed (owner has signed, the counterparty link is live): both signable.
            status = "partially_signed" if agreement.status == PARTIALLY_SIGNED else "sent"
            return AgreementView(
                status=status,
                recipient_email=agreement.recipient_email,
                title=agreement.title,
                document_html=agreement.document_html,
                source=agreement.source,
            )
        finally:
            await self._floor(started)

    # ── sign by token (the counterparty path; requires a verified session email == recipient) ──
    async def sign(
        self,
        *,
        token: str,
        user_id: uuid.UUID,
        signer_email: str,
        signer_name: str,
        ip: str | None,
        user_agent: str | None,
    ) -> SignResponse:
        started = time.monotonic()
        deliver: Agreement | None = None
        try:
            agreement = await self._resolve(token, lock=True)  # FOR UPDATE: serialises the status flip

            if _normalise_email(signer_email) != _normalise_email(agreement.recipient_email):
                raise ForbiddenException(
                    "This agreement was issued to a different email.", code="email_mismatch"
                )

            self._assert_signable(agreement)
            # required_signers=2 is owner-first: refuse a counterparty until the owner's row exists.
            if agreement.required_signers == 2:
                roles = await self._repo.signed_roles(agreement.id)
                if ROLE_OWNER not in roles:
                    raise ConflictException(
                        "The owner has not signed this yet.", code="owner_must_sign_first"
                    )

            now_signed = await self._record_signature(
                agreement, role=ROLE_COUNTERPARTY, signer_user_id=user_id, signer_email=signer_email,
                signer_name=signer_name, ip=ip, user_agent=user_agent,
            )
            await self._repo.commit()  # the legal act is now durable; nothing below may un-sign it
            if now_signed:
                deliver = agreement
        finally:
            await self._floor(started)

        if deliver is not None:
            await self._deliver_executed_copy(deliver)
            return SignResponse(status="signed", download_url=_download_url(deliver.id))
        return SignResponse(status="partially_signed")

    # ── account (ownership-scoped) ──
    async def list_for_user(self, *, user_id: uuid.UUID, limit: int = 100) -> list[AccountAgreement]:
        rows = await self._repo.list_for_user(user_id, limit=limit)
        return [self._account_agreement(a) for a in rows]

    async def list_for_issuer(self, *, issuer_user_id: uuid.UUID, limit: int = 100) -> list[AccountAgreement]:
        rows = await self._repo.list_for_issuer(issuer_user_id, limit=limit)
        return [self._account_agreement(a) for a in rows]

    async def list_signed_for_user(
        self, *, user_id: uuid.UUID, limit: int, offset: int = 0
    ) -> list[AccountAgreement]:
        rows = await self._repo.list_signed_for_user(user_id, limit=limit, offset=offset)
        # One batch read for the in-app Signature record (the evidence is no longer on the document).
        signatures = await self._repo.signatures_for_agreements([a.id for a in rows])
        return [self._account_agreement(a, signatures.get(a.id)) for a in rows]

    async def issued_count_since(self, *, issuer_user_id: uuid.UUID, since: datetime) -> int:
        return await self._repo.count_issued_since(issuer_user_id, since=since)

    async def signed_evaluation_ids(self, *, issuer_user_id: uuid.UUID) -> set[uuid.UUID]:
        return await self._repo.signed_evaluation_ids(issuer_user_id)

    @classmethod
    def _account_agreement(
        cls, a: Agreement, signature: AgreementSignature | None = None
    ) -> AccountAgreement:
        return AccountAgreement(
            id=str(a.id),
            title=a.title,
            status=a.status,
            signed_at=a.signed_at,
            download_url=_download_url(a.id) if a.status == SIGNED else None,
            sent=a.sent_at is not None,
            sent_at=a.sent_at,
            sent_to=a.sent_to or [],
            signature_record=cls._signature_record(signature) if a.status == SIGNED else None,
        )

    @classmethod
    def _signature_record(cls, signature: AgreementSignature | None) -> SignatureRecord | None:
        """Build the calm in-app eIDAS record from the immutable signature row (the evidence is no longer
        rendered onto the document). Returns None when there is no signature yet."""
        if signature is None:
            return None
        return SignatureRecord(
            signer_name=signature.signer_name,
            signer_email=signature.signer_email,
            signed_at=signature.signed_at,
            fingerprint=cls._group_hash(signature.document_sha256),
            note=_EIDAS_NOTE,
        )

    async def render_pdf_for_user(self, *, agreement_id: uuid.UUID, user_id: uuid.UUID) -> bytes:
        agreement = await self._repo.get_for_user_or_issuer(agreement_id, user_id)
        if agreement is None or agreement.status != SIGNED:
            raise NotFoundException("No such document")  # not owned / not signed -> 404, no enumeration
        return await self._render_signed(agreement)

    async def render_pdf_by_id(self, *, agreement_id: uuid.UUID) -> bytes:
        """Unscoped render for the operator dashboard (authz is the operator guard, not ownership)."""
        agreement = await self._repo.get_by_id(agreement_id)
        if agreement is None or agreement.status != SIGNED:
            raise NotFoundException("No such document")
        return await self._render_signed(agreement)

    async def render_certificate_pdf_for_user(self, *, agreement_id: uuid.UUID, user_id: uuid.UUID) -> bytes:
        """The standalone Signature record certificate (0.97.0, eIDAS option B), owner-scoped. Upload path
        only; NEVER token-accessible. 404 if not owned, not signed, or not an upload-source agreement (the
        operator HTML path keeps its embedded footer and has no separate certificate)."""
        agreement = await self._repo.get_for_user_or_issuer(agreement_id, user_id)
        if agreement is None or agreement.status != SIGNED or agreement.source != SOURCE_UPLOAD:
            raise NotFoundException("No such document")
        signatures = await self._repo.get_signatures(agreement.id)
        if not signatures:  # signed implies a signature row; defensive
            raise NotFoundException("No such document")
        return await self._render_certificate_pdf(agreement, signatures)

    async def deliver_to(self, *, agreement_id: uuid.UUID, user_id: uuid.UUID, recipients: list[str]) -> int:
        """Email the executed copy of an owner's signed document to recipients (plain delivery; recipients do
        not sign through Agorem). Owner-scoped (404 if not owned / not signed). **One time per agreement:** the
        first successful send stamps `sent_at`; a second send is refused (409 `already_sent`). The agreement is
        row-locked for the whole send so concurrent sends serialise, and `sent_at` is set only after delivery
        succeeds, so an email outage raises first and never locks the owner out of retrying."""
        owned = await self._repo.get_for_user_or_issuer(agreement_id, user_id)
        if owned is None or owned.status != SIGNED:
            raise NotFoundException("No such document")
        agreement = await self._repo.lock_by_id(agreement_id)  # FOR UPDATE: serialise a double send
        if agreement is None or agreement.status != SIGNED:
            raise NotFoundException("No such document")
        if agreement.sent_at is not None:
            raise ConflictException("This document has already been sent.", code="already_sent")
        pdf_bytes = await self._render_signed(agreement)
        signatures = await self._repo.get_signatures(agreement.id)
        certificate_bytes = await self._certificate_bytes(agreement, signatures)
        sender_name = signatures[0].signer_name if signatures else None
        sent = 0
        for to in recipients:
            await agreements_emails.send_delivered_copy(
                to=to, title=agreement.title, pdf_bytes=pdf_bytes,
                certificate_pdf_bytes=certificate_bytes, sender_name=sender_name,
            )
            sent += 1
        agreement.sent_at = _now()
        agreement.sent_to = recipients  # the one-time send's recipient list (owner-only delivery record)
        await self._repo.commit()
        return sent

    async def render_source_pdf_for_token(self, *, token: str) -> bytes:
        """The counterparty reads an uploaded PDF before signing (bearer = the token; timing-floored)."""
        started = time.monotonic()
        try:
            agreement = await self._resolve(token, lock=False)
            if agreement.source != SOURCE_UPLOAD or not agreement.source_pdf:
                raise NotFoundException("No such document")
            if agreement.status not in (SENT, PARTIALLY_SIGNED, SIGNED):
                raise NotFoundException("No such document")
            return bytes(agreement.source_pdf)
        finally:
            await self._floor(started)

    # ── internal: creation ──
    async def _create_html_agreement(
        self,
        *,
        title: str,
        body_html: str,
        recipient_email: str,
        recipient_user_id: uuid.UUID | None,
        issuer_user_id: uuid.UUID | None,
        required_signers: int,
    ) -> tuple[Agreement, str]:
        recipient = _normalise_email(recipient_email)
        if not recipient:
            raise ValidationException("A recipient email is required")
        clean_title = sanitize_text(dedash(title))
        if not clean_title:
            raise ValidationException("A title is required")
        document_html = _dedash_text_nodes(sanitize_agreement_html(body_html or ""))
        if not document_html.strip():
            raise ValidationException("An agreement body is required")

        secret = secrets.token_urlsafe(32)
        now = _now()
        agreement = Agreement(
            user_id=recipient_user_id,
            issuer_user_id=issuer_user_id,
            recipient_email=recipient,
            title=clean_title,
            source=SOURCE_HTML,
            required_signers=required_signers,
            document_html=document_html,
            document_sha256=_document_hash(clean_title, document_html),
            status=SENT,
            sign_token_hash=hash_secret(secret),
            sent_at=now,
            expires_at=now + timedelta(days=self._settings.agreement_sign_ttl_days),
        )
        await self._repo.add(agreement)
        await self._repo.commit()  # the emailed link must point to a durable row
        return agreement, f"{agreement.id}.{secret}"

    # ── internal: signing ──
    def _assert_signable(self, agreement: Agreement) -> None:
        if agreement.status == SIGNED:
            raise ConflictException("This agreement is already signed.", code="already_signed")
        if agreement.status not in (SENT, PARTIALLY_SIGNED):
            raise ConflictException("This agreement is no longer available to sign.", code="not_signable")
        if self._is_expired(agreement):
            raise ConflictException("This signing link has expired.", code="expired")
        if not self._integrity_ok(agreement):
            logger.error("Agreement %s failed the integrity re-hash; refusing to sign", agreement.id)
            raise ConflictException("This document could not be verified.", code="integrity_error")

    async def _record_signature(
        self,
        agreement: Agreement,
        *,
        role: str,
        signer_user_id: uuid.UUID,
        signer_email: str,
        signer_name: str,
        ip: str | None,
        user_agent: str | None,
        placements: list[dict] | None = None,
        signature_png: bytes | None = None,
        annotations: list[dict] | None = None,
    ) -> bool:
        """Write the immutable signature row for this role; flip status. Returns True if now fully signed.

        Guards a duplicate role under the FOR UPDATE lock (the composite UNIQUE is the final backstop). A
        placed signature (the AI Agreements PDF path) freezes `placements` + `signature_png` + the signer's
        `annotations` (free-text notes) on the row, write-once; the operator HTML path leaves them null.
        """
        if role in await self._repo.signed_roles(agreement.id):
            raise ConflictException("This agreement is already signed.", code="already_signed")
        clean_name = sanitize_text(dedash(signer_name))
        if not clean_name:
            raise ValidationException("A signer name is required")

        signed_at = _now()
        signed_hash = agreement.canonical_pdf_sha256 or agreement.document_sha256
        signature = AgreementSignature(
            agreement_id=agreement.id,
            signer_role=role,
            signer_email=_normalise_email(signer_email),
            signer_name=clean_name,
            document_sha256=signed_hash,
            placements=placements,
            signature_png=signature_png,
            annotations=annotations,
            ip_address=ip,
            user_agent=(user_agent or "")[:512] or None,
            signed_at=signed_at,
        )
        await self._repo.add_signature(signature)
        if role == ROLE_COUNTERPARTY:
            agreement.user_id = signer_user_id  # link the agreement to the verified counterparty's account
        count = await self._repo.count_signatures(agreement.id)
        if count >= agreement.required_signers:
            agreement.status = SIGNED
            agreement.signed_at = signed_at
            return True
        agreement.status = PARTIALLY_SIGNED
        return False

    # ── internal: helpers ──
    def _integrity_ok(self, agreement: Agreement) -> bool:
        """The bytes being signed must be exactly the frozen snapshot. Upload rows anchor on the PDF
        hash; html rows (legacy + new) anchor on title + document_html (keeps the operator path green)."""
        if agreement.canonical_pdf_sha256:
            return (
                agreement.source_pdf is not None
                and _sha256_bytes(bytes(agreement.source_pdf)) == agreement.canonical_pdf_sha256
            )
        return _document_hash(agreement.title, agreement.document_html or "") == agreement.document_sha256

    def _sign_url(self, raw_token: str) -> str:
        return f"{self._settings.frontend_origin}/sign?token={raw_token}"

    async def _send_sign_link(self, agreement: Agreement, raw_token: str) -> None:
        await agreements_emails.send_sign_link(
            to=agreement.recipient_email,
            link=self._sign_url(raw_token),
            title=agreement.title,
        )

    async def _issuer_email(self, issuer_user_id: uuid.UUID | None) -> str:
        if issuer_user_id is None:
            return ""
        return _normalise_email(await self._repo.get_user_email(issuer_user_id) or "")

    async def _resolve(self, token: str, *, lock: bool) -> Agreement:
        """Parse `<agreement_id>.<secret>`, load (optionally FOR UPDATE), bcrypt-verify the secret."""
        token_id, _, secret = (token or "").partition(".")
        if not token_id or not secret:
            verify_secret(secret, _DUMMY_HASH)
            raise NotFoundException("This link is not valid")
        try:
            agreement_id = uuid.UUID(token_id)
        except ValueError as exc:
            verify_secret(secret, _DUMMY_HASH)
            raise NotFoundException("This link is not valid") from exc

        agreement = (
            await self._repo.lock_by_id(agreement_id) if lock else await self._repo.get_by_id(agreement_id)
        )
        if agreement is None or not agreement.sign_token_hash:
            verify_secret(secret, _DUMMY_HASH)
            raise NotFoundException("This link is not valid")
        if not verify_secret(secret, agreement.sign_token_hash):
            raise NotFoundException("This link is not valid")
        return agreement

    @staticmethod
    def _is_expired(agreement: Agreement) -> bool:
        return agreement.expires_at is not None and _now() > agreement.expires_at

    async def _render_signed(self, agreement: Agreement) -> bytes:
        signatures = await self._repo.get_signatures(agreement.id)
        if not signatures:  # signed implies a signature row; defensive
            raise NotFoundException("No such document")
        if agreement.source == SOURCE_UPLOAD and agreement.source_pdf:
            canonical = bytes(agreement.source_pdf)
            # The placed signature (drawn or typed) and the signer's free-text notes are stamped onto the
            # page where the owner put them, and nothing is appended: the signed copy is the owner's own
            # document with the signature on it. The eIDAS evidence is shown in-app as the Signature
            # record (built from the immutable agreement_signatures row), never interleaved into the
            # contract body (changed 2026-06-20).
            placed = next((s for s in signatures if s.placements and s.signature_png), None)
            if placed is not None:
                canonical = await pdf_client.stamp_signature(
                    canonical, list(placed.placements or []), bytes(placed.signature_png),
                    list(placed.annotations or []),
                )
            return canonical
        return await pdf_client.render_pdf(self._build_pdf_html(agreement, signatures))

    async def _deliver_executed_copy(self, agreement: Agreement) -> None:
        """Render the executed PDF + email every party + the operator. Best-effort: never raises."""
        signatures = await self._repo.get_signatures(agreement.id)
        pdf_bytes: bytes | None = None
        try:
            pdf_bytes = await self._render_signed(agreement)
        except Exception:  # noqa: BLE001 — the agreement stays signed; the PDF renders on demand later
            logger.exception("Executed PDF render failed for agreement %s; emailing without attachment", agreement.id)
        certificate_bytes = await self._certificate_bytes(agreement, signatures)

        recipients = {_normalise_email(agreement.recipient_email)}
        issuer_email = await self._issuer_email(agreement.issuer_user_id)
        if issuer_email:
            recipients.add(issuer_email)
        recipients.discard("")
        try:
            for to in recipients:
                await agreements_emails.send_executed_copy(
                    to=to, title=agreement.title, pdf_bytes=pdf_bytes,
                    certificate_pdf_bytes=certificate_bytes,
                )
            operator_to = self._operator_email()
            last = signatures[-1] if signatures else None
            if operator_to and last is not None:
                await agreements_emails.send_operator_executed(
                    to=operator_to,
                    title=agreement.title,
                    agreement_id=str(agreement.id),
                    signer_email=last.signer_email,
                    signer_name=last.signer_name,
                    document_sha256=last.document_sha256,
                    pdf_bytes=pdf_bytes,
                    certificate_pdf_bytes=certificate_bytes,
                )
        except Exception:  # noqa: BLE001 — email is best-effort
            logger.exception("Executed-copy email failed for agreement %s", agreement.id)

    def _operator_email(self) -> str | None:
        emails = self._settings.admin_email_list
        return emails[0] if emails else None

    @staticmethod
    def _clean_document_name(title: str) -> str:
        """A readable document name for the record: drop a trailing .pdf and turn underscores into spaces."""
        name = re.sub(r"\.pdf$", "", title.strip(), flags=re.IGNORECASE)
        name = name.replace("_", " ").strip()
        return name or title.strip()

    @staticmethod
    def _group_hash(value: str) -> str:
        """Group a hex digest into 8-character runs so it reads as quiet evidence, not a wall of characters."""
        return " ".join(value[i : i + 8] for i in range(0, len(value), 8))

    @staticmethod
    def _ev_field(label: str, value: str, sub: str = "") -> str:
        sub_html = f'<p class="ev-sub">{html_lib.escape(sub)}</p>' if sub else ""
        return (
            f'<div class="ev-field"><p class="ev-label">{html_lib.escape(label)}</p>'
            f'<p class="ev-value">{html_lib.escape(value)}</p>{sub_html}</div>'
        )

    def _evidence_fields(self, agreement: Agreement, signatures: list[AgreementSignature]) -> str:
        """The labelled signer / date / document / fingerprint fields, shared by the in-app evidence block and
        the standalone certificate (each wraps them with its own header and note)."""
        fields = [
            self._ev_field("Signed by", sig.signer_name, sig.signer_email)
            + self._ev_field("Date", sig.signed_at.strftime("%Y-%m-%d %H:%M UTC") if sig.signed_at else "")
            for sig in signatures
        ]
        version = signatures[-1].document_sha256 if signatures else ""
        fields.append(self._ev_field("Document", self._clean_document_name(agreement.title)))
        mono = (
            '<div class="ev-field"><p class="ev-label">Document fingerprint (SHA-256)</p>'
            f'<p class="ev-mono">{html_lib.escape(self._group_hash(version))}</p></div>'
        )
        return f'{"".join(fields)}{mono}'

    def _evidence_block(self, agreement: Agreement, signatures: list[AgreementSignature]) -> str:
        """The eIDAS evidence: a calm, labelled record (signer, date, document, fingerprint) + the simple-e-signature note."""
        return (
            '<div class="evidence">'
            '<div class="ev-eyebrow"><span class="ev-rule"></span>Electronic signature</div>'
            '<p class="ev-title">Signature record</p>'
            '<div class="ev-hr"></div>'
            f'{self._evidence_fields(agreement, signatures)}'
            '<div class="ev-hr"></div>'
            f'<p class="ev-note">{html_lib.escape(_EIDAS_NOTE)}</p>'
            "</div>"
        )

    @staticmethod
    def _short_reference(agreement_id: uuid.UUID) -> str:
        """A short human reference (AGM-3F2A9C1B) for the certificate, matching the on-screen document style."""
        return "AGM-" + agreement_id.hex[:8].upper()

    async def _render_certificate_pdf(
        self, agreement: Agreement, signatures: list[AgreementSignature]
    ) -> bytes:
        """Render the standalone Signature record certificate (0.97.0, eIDAS option B): the eIDAS evidence
        wrapped as an Agorem-issued document, no contract body. Deterministic from the immutable
        agreement_signatures row, so a re-render is byte-identical and nothing extra needs to be stored.
        Upload path only (the caller gates on source)."""
        return await pdf_client.render_pdf(self._build_certificate_html(agreement, signatures))

    def _build_certificate_html(self, agreement: Agreement, signatures: list[AgreementSignature]) -> str:
        """The Signature record certificate, composed as a formal print document (not a screen): the wordmark
        letterhead, a full-bleed ink title band (the brand's cream-on-ink moment, edge to edge, never a
        floating card), then a hairline-ruled record of the signature (signatory + verified email, signed-at,
        document, SHA-256 fingerprint) over cream, closed by a quiet provenance foot. A4, NO contract body (the
        signed contract stays a separate PDF). It is a Signature record, not the contract and not a
        binding-proof claim."""
        reference = self._short_reference(agreement.id)
        document = self._clean_document_name(agreement.title)
        version = signatures[-1].document_sha256 if signatures else ""

        def fmt_signed(dt):
            return dt.strftime("%d %B %Y at %H:%M UTC").lstrip("0") if dt else ""

        def row(label, value, sub=""):
            sub_html = "<span class='rsub'>" + html_lib.escape(sub) + "</span>" if sub else ""
            return (
                "<tr><td class='rl'>" + html_lib.escape(label) + "</td>"
                "<td class='rv'>" + html_lib.escape(value) + sub_html + "</td></tr>"
            )

        rows = "".join(
            row("Signatory", sig.signer_name, sig.signer_email + " (verified)")
            + row("Signed", fmt_signed(sig.signed_at))
            for sig in signatures
        )
        rows += row("Document", document)
        rows += (
            "<tr><td class='rl'>Fingerprint</td>"
            "<td class='rv'><span class='mono'>" + html_lib.escape(self._group_hash(version)) + "</span>"
            "<span class='rsub2'>SHA-256</span></td></tr>"
        )

        css = (
            "@page{size:A4;margin:0}"
            "*{box-sizing:border-box}"
            "body{margin:0;background:" + _CREAM + ";color:" + _INK + ";font-family:Inter,Arial,sans-serif;font-size:11pt;line-height:1.6}"
            ".lh{padding:16mm 18mm 9mm}"
            ".lh img{width:104px;display:block}"
            ".band{background:" + _INK + ";padding:13mm 18mm 12mm}"
            ".band .eyebrow{margin:0 0 6mm;font-size:8pt;letter-spacing:0.2em;text-transform:uppercase;color:rgba(244,238,224,0.55)}"
            ".band .rule{display:inline-block;width:24px;height:1px;background:rgba(244,238,224,0.3);vertical-align:middle;margin-right:10px}"
            ".band h1{margin:0;font-family:Georgia,'Cormorant Garamond',serif;font-weight:600;font-size:26pt;line-height:1.15;color:" + _CREAM + "}"
            ".band .ref{margin:6mm 0 0;font-size:9.5pt;letter-spacing:0.08em;color:rgba(244,238,224,0.5)}"
            ".body{padding:11mm 18mm 0}"
            ".rec{width:100%;border-collapse:collapse}"
            ".rec td{padding:5mm 0;border-top:1px solid rgba(28,24,19,0.12);vertical-align:top}"
            ".rec tr:last-child td{border-bottom:1px solid rgba(28,24,19,0.12)}"
            ".rl{width:42mm;font-size:8pt;letter-spacing:0.14em;text-transform:uppercase;color:" + _MUTED + ";padding-top:1mm}"
            ".rv{font-size:11pt;color:" + _INK + "}"
            ".rsub{display:block;font-size:9.5pt;color:" + _MUTED + ";margin-top:1.5mm}"
            ".mono{font-family:'SF Mono','DejaVu Sans Mono',Consolas,monospace;font-size:10pt;color:" + _INK + ";letter-spacing:0.02em;word-break:break-all}"
            ".rsub2{display:block;font-size:7.5pt;letter-spacing:0.12em;text-transform:uppercase;color:" + _MUTED + ";margin-top:2mm}"
            ".note{max-width:128mm;margin:9mm 0 0;font-size:9pt;line-height:1.6;color:" + _MUTED + "}"
            ".foot{position:fixed;bottom:0;left:0;right:0;padding:0 18mm 11mm}"
            ".foot-inner{border-top:1px solid rgba(28,24,19,0.12);padding-top:4mm;font-size:8pt;color:" + _MUTED + "}"
        )
        return (
            "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><style>"
            + css +
            "</style></head><body>"
            "<div class='lh'><img src='" + _WORDMARK_DATA_URI + "' alt='Agorem'></div>"
            "<div class='band'>"
            "<div class='eyebrow'><span class='rule'></span>Electronic signature</div>"
            "<h1>Signature record</h1>"
            "<div class='ref'>" + html_lib.escape(reference) + "</div>"
            "</div>"
            "<div class='body'>"
            "<table class='rec'>" + rows + "</table>"
            "<p class='note'>" + html_lib.escape(_EIDAS_NOTE) + "</p>"
            "</div>"
            "<div class='foot'><div class='foot-inner'>" + html_lib.escape(_CERT_FOOTER) + "</div></div>"
            "</body></html>"
        )
    async def _certificate_bytes(
        self, agreement: Agreement, signatures: list[AgreementSignature]
    ) -> bytes | None:
        """Best-effort companion certificate for the upload path (0.97.0): None for the operator HTML path or
        on a render hiccup, so a certificate failure never blocks delivery of the signed PDF."""
        if agreement.source != SOURCE_UPLOAD or not signatures:
            return None
        try:
            return await self._render_certificate_pdf(agreement, signatures)
        except Exception:  # noqa: BLE001 — the signed PDF still delivers without the certificate
            logger.exception("Certificate render failed for agreement %s; delivering without it", agreement.id)
            return None

    def _build_pdf_html(self, agreement: Agreement, signatures: list[AgreementSignature]) -> str:
        """Wrap the frozen html document in a print stylesheet + the eIDAS evidence record (html source)."""
        return (
            "<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
            "@page{size:A4;margin:24mm 20mm}"
            f"body{{background:{_CREAM};color:{_INK};font-family:Inter,Arial,sans-serif;line-height:1.6;font-size:13px}}"
            "h1,h2,h3,h4{font-family:Georgia,'Cormorant Garamond',serif;line-height:1.25}"
            "h1{font-size:24px;margin:0 0 6px}h2{font-size:18px}h3{font-size:16px;margin:20px 0 6px}"
            "p{margin:0 0 10px}ul,ol{margin:0 0 10px 18px}table{border-collapse:collapse;width:100%}"
            "td,th{border:1px solid rgba(28,24,19,0.25);padding:6px 8px;text-align:left}"
            ".doc-evidence{margin-top:40px}"
            f"{_EVIDENCE_CSS}"
            "</style></head><body>"
            f'<h1>{html_lib.escape(agreement.title)}</h1>'
            f'<div>{agreement.document_html or ""}</div>'
            f'<div class="doc-evidence">{self._evidence_block(agreement, signatures)}</div>'
            "</body></html>"
        )
