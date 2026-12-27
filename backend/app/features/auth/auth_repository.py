"""DB access for users + auth_tokens. Flush, never commit — the request boundary owns the transaction."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.agreement import Agreement
from app.db.models.auth_token import AuthToken
from app.db.models.contract_evaluation import ContractEvaluation
from app.db.models.credit import Subscription, Wallet
from app.db.models.diagnostic import DiagnosticSession
from app.db.models.invoice import InvoiceRead
from app.db.models.knowledge_assistant import KnowledgeAssistant, KnowledgeQuestion, KnowledgeSource
from app.db.models.product import Product, ProductRun
from app.db.models.user import User

# The Knowledge Assistant has no slug column on its usage tables (unlike contract_evaluations),
# so its catalogue slug is duplicated here as a literal rather than imported from the feature, which
# would make auth depend on the knowledge_assistant feature (a layering cycle). Kept in sync with the
# 0045 seed and app/features/knowledge_assistant/constants.py.
_KNOWLEDGE_ASSISTANT_SLUG = "knowledge-assistant"


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


class AuthRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        """The request session, so a composing service (e.g. the free-taste grant) can reuse it."""
        return self._session

    # ── users ──
    async def get_user_by_email(self, email: str) -> User | None:
        return await self._session.scalar(select(User).where(User.email == email))

    async def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self._session.scalar(select(User).where(User.id == user_id))

    async def get_wallet_balance(self, user_id: uuid.UUID) -> int:
        """Read the user's credit balance for the account summary (0 if no wallet exists yet).

        Reads the shared Wallet model directly (no `credits` feature import) to keep auth -> credits
        from becoming a layering cycle; the credits feature owns all wallet writes.
        """
        balance = await self._session.scalar(
            select(Wallet.credits_balance).where(Wallet.user_id == user_id)
        )
        return int(balance) if balance is not None else 0

    async def get_wallet_row(self, user_id: uuid.UUID) -> Wallet | None:
        """The full wallet (both buckets + reset date) for the account summary; None if not created yet.

        Reads the shared Wallet model directly (no `credits` feature import) to avoid an auth -> credits cycle.
        """
        return await self._session.scalar(select(Wallet).where(Wallet.user_id == user_id))

    async def get_subscription(self, user_id: uuid.UUID) -> Subscription | None:
        """The user's plan for the account summary (shared model read; the credits feature owns writes)."""
        return await self._session.scalar(
            select(Subscription).where(Subscription.user_id == user_id)
        )

    async def get_agreements_count(self, user_id: uuid.UUID) -> int:
        """Count the user's signed agreements for the account summary (0 if none).

        Reads the shared Agreement model directly (no `agreements` feature import) to keep auth ->
        agreements from becoming a layering cycle; the agreements feature owns all agreement writes.
        Filtered to status='signed' so the count matches its "Signed documents" contract even once the
        operator surface issues agreements linked at issue time (status sent/void would otherwise inflate it).
        """
        count = await self._session.scalar(
            select(func.count())
            .select_from(Agreement)
            .where(Agreement.user_id == user_id, Agreement.status == "signed")
        )
        return int(count or 0)

    async def list_used_products(self, user_id: uuid.UUID) -> list[tuple[str, int, datetime]]:
        """(slug, run_count, last_used_at) for every product this user has SUCCESSFULLY used >= once.

        Usage lives in four places: `product_runs` (generic products, joined to `products` for the slug),
        `contract_evaluations` (the Scan/Sign product, grouped by its own `product_slug` snapshot since
        0041, so no slug literal), `invoice_reads` (Invoices to Spreadsheet, one charged document read each,
        grouped by its own `product_slug` snapshot, the same 0041 pattern), and the Knowledge Assistant,
        whose owner-side usage is its succeeded question charges (`knowledge_questions.owner_user_id`) plus
        its succeeded source embeds (`knowledge_sources` under the owner's assistant) folded onto the
        `knowledge-assistant` slug. All filtered to status='succeeded'. Shared-model reads (no feature
        imports) so auth never becomes a layering cycle, mirroring `get_agreements_count`. Re-grouped by
        slug in Python so a future double-source slug coalesces; ordered by last_used descending.
        """
        run_rows = (
            await self._session.execute(
                select(Product.slug, func.count(), func.max(ProductRun.created_at))
                .join(Product, Product.id == ProductRun.product_id)
                .where(ProductRun.user_id == user_id, ProductRun.status == "succeeded")
                .group_by(Product.slug)
            )
        ).all()
        eval_rows = (
            await self._session.execute(
                select(
                    ContractEvaluation.product_slug,
                    func.count(),
                    func.max(ContractEvaluation.created_at),
                )
                .where(
                    ContractEvaluation.user_id == user_id,
                    ContractEvaluation.status == "succeeded",
                    ContractEvaluation.product_slug.isnot(None),
                )
                .group_by(ContractEvaluation.product_slug)
            )
        ).all()
        read_rows = (
            await self._session.execute(
                select(
                    InvoiceRead.product_slug,
                    func.count(),
                    func.max(InvoiceRead.created_at),
                )
                .where(
                    InvoiceRead.user_id == user_id,
                    InvoiceRead.status == "succeeded",
                    InvoiceRead.product_slug.isnot(None),
                )
                .group_by(InvoiceRead.product_slug)
            )
        ).all()
        ka_question_count, ka_question_last = (
            await self._session.execute(
                select(func.count(), func.max(KnowledgeQuestion.created_at)).where(
                    KnowledgeQuestion.owner_user_id == user_id,
                    KnowledgeQuestion.status == "succeeded",
                )
            )
        ).one()
        ka_source_count, ka_source_last = (
            await self._session.execute(
                select(func.count(), func.max(KnowledgeSource.created_at))
                .join(KnowledgeAssistant, KnowledgeAssistant.id == KnowledgeSource.assistant_id)
                .where(
                    KnowledgeAssistant.user_id == user_id,
                    KnowledgeSource.status == "succeeded",
                )
            )
        ).one()

        counts: dict[str, int] = {}
        last_used: dict[str, datetime] = {}
        for slug, count, last in run_rows:
            if last is None:
                continue
            counts[slug] = int(count)
            last_used[slug] = last
        for slug, count, last in eval_rows:
            if slug is None or last is None:
                continue
            counts[slug] = counts.get(slug, 0) + int(count)
            prev = last_used.get(slug)
            if prev is None or last > prev:
                last_used[slug] = last
        for slug, count, last in read_rows:
            if slug is None or last is None:
                continue
            counts[slug] = counts.get(slug, 0) + int(count)
            prev = last_used.get(slug)
            if prev is None or last > prev:
                last_used[slug] = last

        ka_count = int(ka_question_count or 0) + int(ka_source_count or 0)
        ka_last = max((d for d in (ka_question_last, ka_source_last) if d is not None), default=None)
        if ka_count > 0 and ka_last is not None:
            counts[_KNOWLEDGE_ASSISTANT_SLUG] = ka_count
            last_used[_KNOWLEDGE_ASSISTANT_SLUG] = ka_last

        return sorted(
            ((slug, counts[slug], last_used[slug]) for slug in counts),
            key=lambda row: row[2],
            reverse=True,
        )

    async def get_products_by_slugs(self, slugs: list[str]) -> list[Product]:
        """The product registry rows for the given slugs (shared-model read), for display enrichment."""
        if not slugs:
            return []
        return list(await self._session.scalars(select(Product).where(Product.slug.in_(slugs))))

    async def get_or_create_user(
        self,
        *,
        email: str,
        name: str | None,
        terms_version: str | None = None,
        marketing_opt_in: bool = False,
    ) -> tuple[User, bool]:
        """Return (user, created), creating it on first verified login. Atomic (ON CONFLICT DO NOTHING)
        so concurrent first-time logins can't 500 on the unique-email constraint; never clobbers an
        existing user's fields (a returning login only updates last_login_at via mark_logged_in).
        Consent (terms_version) and the marketing opt-in apply ONLY to the newly inserted row, so a
        returning user's existing consent is preserved. `created` is True only when this call inserted
        the row (the welcome email is sent once, on that first creation).
        """
        values: dict = {"id": uuid.uuid4(), "email": email, "name": name}
        if terms_version:
            values["terms_accepted_at"] = _now()
            values["terms_version"] = terms_version
        if marketing_opt_in:
            values["marketing_opt_in"] = True
            values["marketing_opt_in_at"] = _now()
        stmt = pg_insert(User).values(**values).on_conflict_do_nothing(index_elements=["email"])
        result = await self._session.execute(stmt)
        created = result.rowcount == 1
        await self._session.flush()
        user = await self.get_user_by_email(email)
        if user is None:  # unreachable — the insert-or-existing guarantees a row
            raise RuntimeError("user row missing after get_or_create")
        return user, created

    async def mark_logged_in(self, user: User) -> None:
        user.last_login_at = _now()
        await self._session.flush()

    async def flush(self) -> None:
        """Flush pending changes to a user the service mutated in place (profile edits, consent backfill)."""
        await self._session.flush()

    async def erase_account(self, user: User, *, tombstone_email: str) -> None:
        """Right to erasure: cancel the plan locally, delete the user's diagnostics (ORM delete cascades
        the transcript), and anonymise the user row in place. Financial records (wallet + ledger) and
        signed agreements are KEPT, de-identified through the now-anonymised user, because accounting and
        eIDAS law require it. The request boundary commits."""
        sub = await self.get_subscription(user.id)
        if sub is not None:
            sub.status = "canceled"
            sub.cancel_at_period_end = False
        sessions = list(
            await self._session.scalars(
                select(DiagnosticSession).where(DiagnosticSession.user_id == user.id)
            )
        )
        for diag in sessions:
            await self._session.delete(diag)
        user.email = tombstone_email
        user.name = None
        user.marketing_opt_in = False
        user.marketing_opt_in_at = None
        user.is_active = False
        user.deleted_at = _now()
        await self._session.flush()

    async def attach_anonymous_diagnostics(self, *, email: str, user_id: uuid.UUID) -> int:
        """Link a verifying user's prior anonymous diagnostics (same email, no user_id) to his account.

        A table-level update on the shared DB (the email is now proven), not a call into the diagnostic
        feature — so the layering stays `diagnostic -> auth`, no cycle. Returns rows linked.
        """
        result = await self._session.execute(
            update(DiagnosticSession)
            .where(DiagnosticSession.email == email, DiagnosticSession.user_id.is_(None))
            .values(user_id=user_id)
        )
        await self._session.flush()
        return result.rowcount or 0

    # ── auth tokens ──
    async def expire_active_tokens(self, *, email: str, kind: str) -> None:
        """Latest-valid-wins: consume still-active tokens of this (email, kind) before issuing a new one.

        This keeps the per-code attempt cap from being multiplied by re-requesting codes.
        """
        stmt = update(AuthToken).where(
            AuthToken.email == email, AuthToken.kind == kind, AuthToken.consumed_at.is_(None)
        )
        await self._session.execute(stmt.values(consumed_at=_now()))
        await self._session.flush()

    async def create_token(
        self,
        *,
        email: str,
        kind: str,
        secret_hash: str,
        expires_at: datetime,
        name: str | None = None,
    ) -> AuthToken:
        token = AuthToken(
            email=email,
            kind=kind,
            secret_hash=secret_hash,
            expires_at=expires_at,
            name=name,
        )
        self._session.add(token)
        await self._session.flush()
        return token

    async def get_active_token_by_id(self, token_id: uuid.UUID, *, kind: str) -> AuthToken | None:
        return await self._session.scalar(
            select(AuthToken)
            .where(
                AuthToken.id == token_id,
                AuthToken.kind == kind,
                AuthToken.consumed_at.is_(None),
                AuthToken.expires_at > _now(),
            )
            .with_for_update()
        )

    async def get_active_login(self, *, email: str) -> AuthToken | None:
        return await self._session.scalar(
            select(AuthToken)
            .where(
                AuthToken.email == email,
                AuthToken.kind == "login",
                AuthToken.consumed_at.is_(None),
                AuthToken.expires_at > _now(),
            )
            .order_by(AuthToken.created_at.desc())
            .limit(1)
            .with_for_update()
        )

    async def mark_consumed(self, token: AuthToken) -> None:
        token.consumed_at = _now()
        await self._session.flush()

    async def register_failed_attempt(self, token: AuthToken, *, max_attempts: int) -> None:
        """Durably record a failed verification (own commit). A brute-force counter MUST survive the
        request's error rollback — otherwise the attempt cap never persists. The row is already locked
        by this session's FOR UPDATE read, so committing here releases that lock (no second-session deadlock).
        """
        token.attempts += 1
        if token.attempts >= max_attempts:
            token.consumed_at = _now()
        await self._session.commit()
