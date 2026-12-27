"""DB access for agreements + signatures. Flush, never commit (the service owns the sign commit boundary).

Account reads are ownership-scoped: every lookup is filtered by user_id, so a non-owner gets nothing
(404, no enumeration). The token-addressed paths look up by id (the token's selector) and verify the
secret in the service.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.agreement import Agreement, AgreementSignature
from app.db.models.user import User


class AgreementsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ── transaction control (the sign flow commits the legal act before the best-effort PDF/email) ──
    async def commit(self) -> None:
        await self._session.commit()

    # ── writes ──
    async def add(self, agreement: Agreement) -> Agreement:
        self._session.add(agreement)
        await self._session.flush()
        return agreement

    async def add_signature(self, signature: AgreementSignature) -> AgreementSignature:
        self._session.add(signature)
        await self._session.flush()
        return signature

    # ── token-addressed lookups (the agreement id is the token's selector) ──
    async def get_by_id(self, agreement_id: uuid.UUID) -> Agreement | None:
        return await self._session.scalar(select(Agreement).where(Agreement.id == agreement_id))

    async def lock_by_id(self, agreement_id: uuid.UUID) -> Agreement | None:
        """Row-locked read (FOR UPDATE) so concurrent sign attempts serialise on the status transition."""
        return await self._session.scalar(
            select(Agreement).where(Agreement.id == agreement_id).with_for_update()
        )

    async def get_signature(self, agreement_id: uuid.UUID) -> AgreementSignature | None:
        return await self._session.scalar(
            select(AgreementSignature)
            .where(AgreementSignature.agreement_id == agreement_id)
            .order_by(AgreementSignature.signed_at)
        )

    async def get_signatures(self, agreement_id: uuid.UUID) -> list[AgreementSignature]:
        """All signatures for an agreement, in signing order (owner first when there are two)."""
        return list(
            await self._session.scalars(
                select(AgreementSignature)
                .where(AgreementSignature.agreement_id == agreement_id)
                .order_by(AgreementSignature.signed_at)
            )
        )

    async def signatures_for_agreements(
        self, agreement_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, AgreementSignature]:
        """The signature evidence for a set of agreements, earliest per agreement (the owner for an
        upload-source signed document), in ONE query (no N+1 for the documents list's in-app record)."""
        if not agreement_ids:
            return {}
        rows = await self._session.scalars(
            select(AgreementSignature)
            .where(AgreementSignature.agreement_id.in_(agreement_ids))
            .order_by(AgreementSignature.agreement_id, AgreementSignature.signed_at)
        )
        out: dict[uuid.UUID, AgreementSignature] = {}
        for sig in rows:
            out.setdefault(sig.agreement_id, sig)  # earliest per agreement (the owner signature)
        return out

    async def signed_roles(self, agreement_id: uuid.UUID) -> set[str]:
        rows = await self._session.scalars(
            select(AgreementSignature.signer_role).where(AgreementSignature.agreement_id == agreement_id)
        )
        return set(rows)

    async def count_signatures(self, agreement_id: uuid.UUID) -> int:
        return len(await self.signed_roles(agreement_id))

    async def get_user_email(self, user_id: uuid.UUID) -> str | None:
        return await self._session.scalar(select(User.email).where(User.id == user_id))

    # ── account (ownership-scoped) ──
    async def get_agreement_for_evaluation(
        self, evaluation_id: uuid.UUID, issuer_user_id: uuid.UUID
    ) -> Agreement | None:
        """The agreement (if any) the owner already created from this scan (idempotent signing)."""
        return await self._session.scalar(
            select(Agreement).where(
                Agreement.evaluation_id == evaluation_id,
                Agreement.issuer_user_id == issuer_user_id,
            )
        )

    async def get_for_user_or_issuer(self, agreement_id: uuid.UUID, user_id: uuid.UUID) -> Agreement | None:
        """A single agreement readable by either the signer (user_id) or the issuer (issuer_user_id)."""
        return await self._session.scalar(
            select(Agreement).where(
                Agreement.id == agreement_id,
                or_(Agreement.user_id == user_id, Agreement.issuer_user_id == user_id),
            )
        )

    async def list_for_user(self, user_id: uuid.UUID, *, limit: int) -> list[Agreement]:
        return list(
            await self._session.scalars(
                select(Agreement)
                .where(Agreement.user_id == user_id)
                .order_by(Agreement.created_at.desc())
                .limit(limit)
            )
        )

    async def list_for_issuer(self, issuer_user_id: uuid.UUID, *, limit: int) -> list[Agreement]:
        return list(
            await self._session.scalars(
                select(Agreement)
                .where(Agreement.issuer_user_id == issuer_user_id)
                .order_by(Agreement.created_at.desc())
                .limit(limit)
            )
        )

    async def list_signed_for_user(
        self, user_id: uuid.UUID, *, limit: int, offset: int = 0
    ) -> list[Agreement]:
        """The owner's signed documents, newest signed first, paged at the database (LIMIT/OFFSET) so the
        'your documents' list never has to fetch-then-filter the whole history."""
        return list(
            await self._session.scalars(
                select(Agreement)
                .where(Agreement.user_id == user_id, Agreement.status == "signed")
                .order_by(Agreement.signed_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )

    async def signed_evaluation_ids(self, issuer_user_id: uuid.UUID) -> set[uuid.UUID]:
        """The evaluation ids the owner has already turned into a signed document (for the 'signed' flag)."""
        rows = await self._session.scalars(
            select(Agreement.evaluation_id).where(
                Agreement.issuer_user_id == issuer_user_id,
                Agreement.status == "signed",
                Agreement.evaluation_id.is_not(None),
            )
        )
        return {r for r in rows if r is not None}

    async def count_issued_since(self, issuer_user_id: uuid.UUID, *, since: datetime) -> int:
        from sqlalchemy import func

        value = await self._session.scalar(
            select(func.count())
            .select_from(Agreement)
            .where(Agreement.issuer_user_id == issuer_user_id, Agreement.created_at >= since)
        )
        return int(value or 0)

    # ── operator reads (the admin feature is operator-guarded; these are intentionally unscoped) ──
    async def list_all(
        self, *, status: str | None, date_from: datetime | None, date_to: datetime | None, limit: int
    ) -> list[Agreement]:
        stmt = select(Agreement)
        if status is not None:
            stmt = stmt.where(Agreement.status == status)
        if date_from is not None:
            stmt = stmt.where(Agreement.created_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(Agreement.created_at <= date_to)
        return list(
            await self._session.scalars(
                stmt.order_by(Agreement.created_at.desc()).limit(limit)
            )
        )
