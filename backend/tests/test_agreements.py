"""Agreements & e-signing: the trust + evidence behaviour (eIDAS), endpoint-level over the real app.

Offline: a fake PDF backend + captured emails (the `agreements_env` fixture). Asserts the contract: a frozen
document is sanitised (script stripped, structure kept, de-dashed) and viewable by token; signing requires a
verified session whose email MATCHES the recipient; a successful sign flips status, writes an IMMUTABLE
signature row, and freezes the exact document hash signed; a re-sign, a tampered document, an expired link,
and a void link are all refused; an unknown token is a 404 (no enumeration); the PDF is owner-only (BOLA);
and concurrent signs are first-wins (a row lock).
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import update

from app.db.models.agreement import Agreement
from app.db.session import async_session_factory
from tests.auth_helpers import (
    agreement_row,
    authed_client,
    create_user,
    issue_agreement,
    make_client,
    signature_row,
    void_agreement,
)


class TestIssueAndView:
    async def test_issue_emails_link_and_view_sanitises_the_frozen_document(self, agreements_env):
        _, email = await create_user()
        aid, token = await issue_agreement(
            email,
            title="Service Agreement Test",
            body_html="<h3>Article 1</h3><p>The Provider — Example Studio builds it.</p><script>alert('xss')</script>",
        )
        assert any(kind == "sign_link" for kind, _ in agreements_env["emails"])
        async with make_client() as anon:
            response = await anon.get(f"/api/agreements/sign/{token}")
        assert response.status_code == 200
        view = response.json()
        assert view["status"] == "sent" and view["recipient_email"] == email
        doc = view["document_html"]
        assert "<script" not in doc.lower()  # the narrow allowlist stripped it
        assert "<h3" in doc and "<p" in doc  # structure kept
        assert "—" not in doc and "—" not in view["title"]  # de-dashed (no em dash reaches the client)

    async def test_de_dash_strips_visible_text_but_preserves_href_urls(self, agreements_env):
        import re

        _, email = await create_user()
        _, token = await issue_agreement(
            email,
            title="Linked Agreement",
            body_html='<p>See the <a href="https://x.test/sow/acme--corp-2025">statement of work — final</a>.</p>',
        )
        async with make_client() as anon:
            doc = (await anon.get(f"/api/agreements/sign/{token}")).json()["document_html"]
        assert "acme--corp-2025" in doc  # the href URL keeps its hyphens (attributes are never de-dashed)
        visible = re.sub(r"<[^>]*>", "", doc)
        assert "—" not in visible  # only the visible text is de-dashed


class TestSignFlow:
    async def _issued(self):
        uid, email = await create_user()
        aid, token = await issue_agreement(email)
        return uid, email, aid, token

    async def test_sign_requires_a_verified_session_401(self, agreements_env):
        _, _, _, token = await self._issued()
        async with make_client() as anon:
            response = await anon.post(f"/api/agreements/sign/{token}", json={"signer_name": "X"})
        assert response.status_code == 401

    async def test_signer_email_must_match_recipient_403(self, agreements_env):
        _, _, aid, token = await self._issued()
        other_id, other_email = await create_user()
        async with authed_client(other_id, other_email) as other:
            response = await other.post(f"/api/agreements/sign/{token}", json={"signer_name": "Bruno"})
        assert response.status_code == 403
        assert (await agreement_row(aid)).status == "sent"  # a 403 never signs
        assert (await signature_row(aid)) is None  # and writes no evidence row (the check precedes recording)

    async def test_blank_signer_name_422(self, agreements_env):
        uid, email, _, token = await self._issued()
        async with authed_client(uid, email) as owner:
            response = await owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "   "})
        assert response.status_code == 422

    async def test_recipient_signs_and_freezes_immutable_evidence(self, agreements_env):
        uid, email, aid, token = await self._issued()
        before = await agreement_row(aid)
        async with authed_client(uid, email) as owner:
            response = await owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"})
        assert response.status_code == 200 and response.json()["status"] == "signed"
        agr = await agreement_row(aid)
        assert agr.status == "signed" and agr.user_id == uid and agr.signed_at is not None
        sig = await signature_row(aid)
        assert sig is not None
        assert sig.signer_email == email  # the verified signer, not a client-supplied value
        assert sig.document_sha256 == before.document_sha256  # froze the exact version signed
        assert any(kind == "executed" for kind, _ in agreements_env["emails"])

    async def test_re_sign_is_409(self, agreements_env):
        uid, email, _, token = await self._issued()
        async with authed_client(uid, email) as owner:
            await owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"})
            again = await owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"})
        assert again.status_code == 409 and "already" in again.text.lower()

    async def test_tampered_document_is_refused_409_and_not_signed(self, agreements_env):
        uid, email, aid, token = await self._issued()
        async with async_session_factory() as session:
            await session.execute(
                update(Agreement).where(Agreement.id == uuid.UUID(aid)).values(document_html="<p>TAMPERED</p>")
            )
            await session.commit()
        async with authed_client(uid, email) as owner:
            response = await owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"})
        assert response.status_code == 409  # the integrity re-hash caught the tamper
        assert (await agreement_row(aid)).status == "sent"
        assert (await signature_row(aid)) is None  # the integrity guard precedes any evidence write

    async def test_expired_link_is_refused_409(self, agreements_env):
        uid, email, aid, token = await self._issued()
        async with async_session_factory() as session:
            await session.execute(
                update(Agreement)
                .where(Agreement.id == uuid.UUID(aid))
                .values(expires_at=datetime.now(tz=timezone.utc) - timedelta(days=1))
            )
            await session.commit()
        async with authed_client(uid, email) as owner:
            response = await owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"})
        assert response.status_code == 409 and "expired" in response.text.lower()

    async def test_void_link_is_refused_409(self, agreements_env):
        uid, email, aid, token = await self._issued()
        await void_agreement(aid)
        async with authed_client(uid, email) as owner:
            response = await owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"})
        assert response.status_code == 409  # a void agreement is terminal, not signable
        assert (await agreement_row(aid)).status == "void"

    async def test_unknown_token_is_404_no_enumeration(self, agreements_env):
        async with make_client() as anon:
            assert (await anon.get("/api/agreements/sign/not-a-real-token")).status_code == 404
            assert (await anon.get(f"/api/agreements/sign/{uuid.uuid4()}.deadbeefsecret")).status_code == 404

    async def test_pdf_render_failure_after_the_flip_never_un_signs(self, agreements_env):
        uid, email, aid, token = await self._issued()
        agreements_env["fake"].fail = True  # the post-commit PDF render now raises
        async with authed_client(uid, email) as owner:
            response = await owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"})
        assert response.status_code == 200 and response.json()["status"] == "signed"
        # the legal act committed first; a best-effort PDF/email failure afterward never un-signs
        assert (await agreement_row(aid)).status == "signed"
        assert (await signature_row(aid)) is not None


class TestOwnershipAndConcurrency:
    async def test_pdf_is_owner_only_404_for_others(self, agreements_env):
        uid, email = await create_user()
        aid, token = await issue_agreement(email)
        async with authed_client(uid, email) as owner:
            await owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"})
            owner_pdf = await owner.get(f"/api/agreements/{aid}/pdf")
        assert owner_pdf.status_code == 200 and "application/pdf" in owner_pdf.headers.get("content-type", "")
        other_id, other_email = await create_user()
        async with authed_client(other_id, other_email) as other:
            other_pdf = await other.get(f"/api/agreements/{aid}/pdf")
        assert other_pdf.status_code == 404  # BOLA-safe: no cross-user access, no enumeration

    async def test_concurrent_sign_is_first_wins(self, agreements_env):
        uid, email = await create_user()
        aid, token = await issue_agreement(email)
        async with authed_client(uid, email) as owner:
            first, second = await asyncio.gather(
                owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"}),
                owner.post(f"/api/agreements/sign/{token}", json={"signer_name": "Maria Rossi"}),
                return_exceptions=True,
            )
        codes = sorted(r.status_code for r in (first, second) if isinstance(r, httpx.Response))
        assert codes == [200, 409]  # exactly one wins the row lock
        assert (await signature_row(aid)) is not None  # exactly one evidence row
