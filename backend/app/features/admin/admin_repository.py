"""DB access for the Operator Dashboard: the leads overlay, analytics aggregates, user lookups.

Read-mostly. It composes existing tables (`diagnostic_sessions`, `credit_transactions`, `wallets`,
`product_runs`, `app_settings`) and owns only the thin `leads` overlay (a `contacted` flag + one note).
It never writes `credit_transactions`, `wallets`, `product_runs`, or `agreement_signatures`. Flush, not
commit (the request boundary owns the transaction); analytics are pure ORM aggregates, windowed.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.app_settings import AppSetting
from app.db.models.credit import CreditTransaction, Subscription, Wallet
from app.db.models.diagnostic import DiagnosticSession
from app.db.models.lead import Lead
from app.db.models.product import Product, ProductRun
from app.db.models.user import User

# A subscription grants access (and so counts as "subscribed") while active or past_due (Model C).
_ACTIVE_SUB_STATUSES = ("active", "past_due")


def _escape_like(value: str) -> str:
    """Escape LIKE/ILIKE wildcards so a literal % or _ in the operator's search cannot widen the match."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class AdminRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        """The shared request session, so matching can reconcile in the same transaction as a lead erase."""
        return self._session

    async def flush(self) -> None:
        await self._session.flush()

    # ── leads pipeline (a client list, overlay over diagnostic_sessions) ──
    async def list_completed_with_lead(
        self,
    ) -> list[tuple[DiagnosticSession, Lead | None, str | None]]:
        """Every completed diagnostic that has an email (its own, or the signed-in user's), newest first,
        with its optional lead overlay and the fallback user email.

        Grouping by client happens in the service: volume is low, so this loads the set and groups in
        Python rather than maintaining a keyset cursor over a grouped query.
        """
        stmt = (
            select(DiagnosticSession, Lead, User.email)
            .outerjoin(Lead, Lead.session_id == DiagnosticSession.id)
            .outerjoin(User, User.id == DiagnosticSession.user_id)
            .where(
                DiagnosticSession.status == "completed",
                func.coalesce(DiagnosticSession.email, User.email).is_not(None),
            )
            .order_by(DiagnosticSession.created_at.desc())
        )
        rows = await self._session.execute(stmt)
        return [(r[0], r[1], r[2]) for r in rows.all()]

    async def get_session(self, session_id: uuid.UUID) -> DiagnosticSession | None:
        """Light read (no transcript) for the patch path that only needs to confirm the session exists."""
        return await self._session.scalar(
            select(DiagnosticSession).where(DiagnosticSession.id == session_id)
        )

    async def get_session_with_messages(self, session_id: uuid.UUID) -> DiagnosticSession | None:
        return await self._session.scalar(
            select(DiagnosticSession)
            .where(DiagnosticSession.id == session_id)
            .options(selectinload(DiagnosticSession.messages))
        )

    async def get_lead_by_session(self, session_id: uuid.UUID) -> Lead | None:
        return await self._session.scalar(select(Lead).where(Lead.session_id == session_id))

    async def get_or_create_lead(self, session_id: uuid.UUID) -> Lead:
        """Materialise the lead overlay on first operator touch (idempotent under a concurrent touch)."""
        await self._session.execute(
            pg_insert(Lead)
            .values(id=uuid.uuid4(), session_id=session_id)
            .on_conflict_do_nothing(index_elements=[Lead.session_id])
        )
        await self._session.flush()
        lead = await self.get_lead_by_session(session_id)
        assert lead is not None  # just inserted or already present
        return lead

    async def delete_session(self, session_id: uuid.UUID) -> int:
        """Erase a diagnostic session (its lead + messages cascade). Returns rows deleted."""
        result = await self._session.execute(
            delete(DiagnosticSession).where(DiagnosticSession.id == session_id)
        )
        await self._session.flush()
        return result.rowcount or 0

    # ── analytics (read-only ORM aggregates over [from, to]) ──
    async def revenue_breakdown_cents(
        self, *, date_from: datetime, date_to: datetime
    ) -> tuple[int, int]:
        """Euro received in the window, split (one-time top-ups, subscription payments).

        Both are `amount_cents` rows in `credit_transactions`; a subscription payment is a
        `subscription_started` (activation) or `subscription_renewed` (paid renewal) row. The zero-credit
        `subscription_canceled` / `subscription_payment_failed` rows carry no `amount_cents` and never
        count as revenue. Counting only `topup` would make every euro of subscription revenue invisible.
        """
        rows = (
            await self._session.execute(
                select(
                    CreditTransaction.kind,
                    func.coalesce(func.sum(CreditTransaction.amount_cents), 0),
                )
                .where(
                    CreditTransaction.kind.in_(
                        ("topup", "subscription_started", "subscription_renewed")
                    ),
                    CreditTransaction.created_at >= date_from,
                    CreditTransaction.created_at <= date_to,
                )
                .group_by(CreditTransaction.kind)
            )
        ).all()
        by_kind = {str(k): int(v or 0) for k, v in rows}
        subscriptions = by_kind.get("subscription_started", 0) + by_kind.get("subscription_renewed", 0)
        return by_kind.get("topup", 0), subscriptions

    async def topups(self, *, date_from: datetime, date_to: datetime) -> tuple[int, int]:
        row = (
            await self._session.execute(
                select(
                    func.count(),
                    func.coalesce(func.sum(CreditTransaction.credits_delta), 0),
                ).where(
                    CreditTransaction.kind == "topup",
                    CreditTransaction.created_at >= date_from,
                    CreditTransaction.created_at <= date_to,
                )
            )
        ).one()
        return int(row[0] or 0), int(row[1] or 0)

    async def consumption_credits(self, *, date_from: datetime, date_to: datetime) -> int:
        value = await self._session.scalar(
            select(func.coalesce(func.sum(CreditTransaction.credits_delta), 0)).where(
                CreditTransaction.kind == "spend",
                CreditTransaction.created_at >= date_from,
                CreditTransaction.created_at <= date_to,
            )
        )
        return -int(value or 0)  # spends are negative deltas; report consumption as a positive number

    async def product_run_counts(
        self, *, date_from: datetime, date_to: datetime
    ) -> list[tuple[uuid.UUID, str, int]]:
        rows = await self._session.execute(
            select(ProductRun.product_id, ProductRun.status, func.count())
            .where(ProductRun.created_at >= date_from, ProductRun.created_at <= date_to)
            .group_by(ProductRun.product_id, ProductRun.status)
            .order_by(ProductRun.product_id, ProductRun.status)
        )
        return [(r[0], r[1], int(r[2])) for r in rows.all()]

    async def active_user_count(self, *, date_from: datetime, date_to: datetime) -> int:
        """Distinct users active in the window: ran a product, or moved credits (joined via wallets)."""
        run_users = set(
            await self._session.scalars(
                select(ProductRun.user_id).where(
                    ProductRun.created_at >= date_from, ProductRun.created_at <= date_to
                )
            )
        )
        tx_users = set(
            await self._session.scalars(
                select(Wallet.user_id)
                .join(CreditTransaction, CreditTransaction.wallet_id == Wallet.id)
                .where(
                    CreditTransaction.created_at >= date_from, CreditTransaction.created_at <= date_to
                )
            )
        )
        return len(run_users | tx_users)

    # ── accounts view (point-in-time account base + a searchable, moderatable list) ──
    async def account_metrics(self) -> dict[str, int]:
        """Five point-in-time counts over every real account (deleted/anonymised rows excluded).

        The operator's own account is counted like any other, so his own subscription shows.
        """
        total_users = await self._session.scalar(
            select(func.count()).select_from(User).where(User.deleted_at.is_(None))
        )
        active_subscriptions = await self._session.scalar(
            select(func.count())
            .select_from(Subscription)
            .join(User, User.id == Subscription.user_id)
            .where(Subscription.status.in_(_ACTIVE_SUB_STATUSES), User.deleted_at.is_(None))
        )
        blocked = await self._session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.is_active.is_(False), User.deleted_at.is_(None))
        )
        deleted = await self._session.scalar(
            select(func.count()).select_from(User).where(User.deleted_at.is_not(None))
        )
        total = int(total_users or 0)
        active = int(active_subscriptions or 0)
        return {
            "total_users": total,
            "active_subscriptions": active,
            "unsubscribed_users": total - active,  # non-deleted, non-operator accounts with no active/past_due plan
            "blocked_accounts": int(blocked or 0),
            "deleted_accounts": int(deleted or 0),
        }

    async def list_accounts(
        self, *, search: str | None, status: str, limit: int, offset: int
    ) -> tuple[list[tuple[User, str | None]], bool]:
        """Non-deleted accounts (newest first, the operator's own row included) with their subscription status.

        Fetches limit+1 to derive has_more without a second COUNT. `search` is a case-insensitive email
        substring (its wildcards escaped). `status` filters by moderation state: 'all', 'active'
        (is_active true), or 'blocked' (is_active false). One subscription per user, so the join cannot fan out.
        """
        stmt = (
            select(User, Subscription.status)
            .outerjoin(Subscription, Subscription.user_id == User.id)
            .where(User.deleted_at.is_(None))
        )
        if status == "active":
            stmt = stmt.where(User.is_active.is_(True))
        elif status == "blocked":
            stmt = stmt.where(User.is_active.is_(False))
        if search:
            stmt = stmt.where(User.email.ilike(f"%{_escape_like(search)}%", escape="\\"))
        stmt = stmt.order_by(User.created_at.desc()).offset(offset).limit(limit + 1)
        rows = (await self._session.execute(stmt)).all()
        has_more = len(rows) > limit
        return [(r[0], r[1]) for r in rows[:limit]], has_more

    # ── products (operator-managed lifecycle: read every product incl. unreleased; the service mutates + flushes) ──
    async def list_products_with_run_counts(self) -> list[tuple[Product, int]]:
        """Every product (incl. draft + retired) in catalogue order, each with its lifetime run count."""
        run_counts = (
            select(ProductRun.product_id, func.count().label("c"))
            .group_by(ProductRun.product_id)
            .subquery()
        )
        rows = await self._session.execute(
            select(Product, func.coalesce(run_counts.c.c, 0))
            .outerjoin(run_counts, run_counts.c.product_id == Product.id)
            .order_by(Product.sort_order, Product.slug)
        )
        return [(r[0], int(r[1])) for r in rows.all()]

    async def get_product_by_slug(self, slug: str) -> Product | None:
        return await self._session.scalar(select(Product).where(Product.slug == slug))

    # ── user lookups (the operator free-credit grant resolves a user by email or id) ──
    async def get_user_by_email(self, email: str) -> User | None:
        return await self._session.scalar(select(User).where(User.email == email))

    async def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self._session.scalar(select(User).where(User.id == user_id))

    # ── app_settings read (the operator free-credit grant reads its bounded cap) ──
    async def get_setting(self, key: str) -> Any | None:
        return await self._session.scalar(select(AppSetting.value).where(AppSetting.key == key))

    async def set_setting(self, key: str, value: Any) -> None:
        """Upsert an operator-managed app_settings row (the site announcement/maintenance toggles)."""
        await self._session.execute(
            pg_insert(AppSetting)
            .values(key=key, value=value)
            .on_conflict_do_update(index_elements=[AppSetting.key], set_={"value": value})
        )
        await self._session.flush()

