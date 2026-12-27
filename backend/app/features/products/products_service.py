"""Products business logic: the registry reads + the credit-charged run lifecycle.

Run lifecycle (charge-then-execute-then-settle, made cancellation- and crash-safe):
  1. Load the active product + its handler; validate input via the handler's model (422 on bad input).
  2. Compute cost_credits SERVER-SIDE from the product's pricing (never client-trusted).
  3. Create a pending run row.
  4. CHARGE in a short transaction: credits.spend(idempotency_key=run_id). On insufficient credits the
     pending run is rolled back (no charge) and PaymentException propagates (402). Commit the charge so
     the wallet FOR UPDATE lock is released BEFORE the slow handler runs.
  5. EXECUTE + SETTLE inside `asyncio.shield`, with an overall wall-clock cap, on a FRESH session:
       - shield: a client disconnect cancels the request but NOT the settle, so the status write is never
         stranded by a `CancelledError`.
       - fresh session: a poisoned/closed request transaction can never swallow the status write.
       - on success -> succeeded + output; on any failure -> failed. NO-AUTO-REFUND (0.97.0): the charge is
         final on every outcome; the settle never credit-backs.
  6. Boot `sweep()` is the final backstop: it marks any run stuck in 'running' past the cap (a process crash
     mid-run) failed, without crediting back.

NO-AUTO-REFUND (0.97.0 drain-protection principle): a charged run stays charged on every outcome, including a
system failure. The only reversal is a manual operator credit grant via the Report-a-problem flow. Only a
pre-charge refusal (bad input, insufficient credits, before the spend commits) leaves the user uncharged.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import (
    ConflictException,
    NotFoundException,
    PaymentException,
    ValidationException,
)
from app.core.request_context import use_request_context
from app.db.models.product import Product, ProductRun
from app.db.models.user import User
from app.db.session import async_session_factory
from app.features.credits.credits_service import CreditsService
from app.features.products import lifecycle
from app.features.products.products_handlers import HANDLERS
from app.features.products.products_repository import ProductsRepository

logger = logging.getLogger(__name__)

# Overall wall-clock cap for a synchronous run (a handler may make up to two ~60s LLM turns).
_HANDLER_TIMEOUT = 150.0
# A run still 'running' this long after creation crashed mid-flight; the boot sweep recovers it.
_STRANDED_AFTER_MINUTES = 15


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


@dataclass(frozen=True)
class RunOutcome:
    run_id: uuid.UUID
    status: str
    cost_credits: int
    output: dict[str, Any] | None
    error: str | None


class ProductsService:
    def __init__(
        self, repository: ProductsRepository, *, credits: CreditsService
    ) -> None:
        self._repo = repository
        self._credits = credits

    # ── reads ──
    async def list_products(
        self, *, limit: int, offset: int, email: str | None = None
    ) -> tuple[list[dict[str, Any]], bool]:
        """One page of active products + whether more remain (the repo over-fetches by one). The operator
        sees drafts too; a coming_soon/beta/maintenance product is listed (rendered non-runnable)."""
        products = await self._repo.list_active_products(
            limit=limit, offset=offset, include_drafts=lifecycle.is_operator(email)
        )
        has_more = len(products) > limit
        return [self._summary(p, email) for p in products[:limit]], has_more

    async def get_product_detail(self, *, slug: str, email: str | None = None) -> dict[str, Any]:
        product = await self._repo.get_active_product_by_slug(
            slug, include_drafts=lifecycle.is_operator(email)
        )
        if product is None:
            raise NotFoundException("No such product")
        runnable = lifecycle.is_runnable(product, email=email)
        return {
            "slug": product.slug,
            **self._english(product.content),
            "cost_credits": self._compute_cost(product.pricing),
            "input_schema": product.input_schema or {},
            "status": product.status,
            "runnable": runnable,
            "notice": None if runnable else lifecycle.resolve_notice(product),
        }

    async def list_runs(self, *, user_id: uuid.UUID, limit: int) -> list[tuple[ProductRun, str]]:
        return await self._repo.list_runs_for_user(user_id, limit=limit)

    async def get_run(self, *, run_id: uuid.UUID, user_id: uuid.UUID) -> tuple[ProductRun, str]:
        row = await self._repo.get_run_for_user(run_id, user_id)
        if row is None:
            raise NotFoundException("No such run")  # also covers a non-owner (no enumeration)
        return row

    # ── run lifecycle ──
    async def run(self, *, slug: str, user: User, raw_input: dict[str, Any]) -> RunOutcome:
        product = await self._repo.get_active_product_by_slug(
            slug, include_drafts=lifecycle.is_operator(user.email)
        )
        if product is None:
            raise NotFoundException("No such product")  # also a draft for a non-operator (invisible)
        if not lifecycle.is_runnable(product, email=user.email):
            # coming_soon / beta-as-non-tester / maintenance: visible but not runnable. Refused BEFORE any charge.
            raise ConflictException(
                "This product is not available yet", code=lifecycle.conflict_code(product)
            )
        handler = HANDLERS.get(slug)
        if handler is None:
            raise NotFoundException("This product cannot be run right now")  # registry/seed mismatch

        try:
            validated = handler.input_model(**(raw_input or {})).model_dump()
        except PydanticValidationError:
            raise ValidationException("Invalid input for this product")

        cost = self._compute_cost(product.pricing)
        run = await self._repo.create_run(
            product_id=product.id, user_id=user.id, input=validated, cost_credits=cost
        )

        # ── charge (short tx; the wallet lock is released before the slow handler) ──
        if cost > 0:
            try:
                tx = await self._credits.spend(
                    user.id, credits=cost, product_run_id=run.id, idempotency_key=run.id.hex,
                    product_slug=product.slug,
                )
            except PaymentException:
                await self._repo.rollback()  # discard the pending run; nothing charged
                raise  # -> 402 insufficient_credits
            run.credit_transaction_id = tx.id
        run.status = "running"
        await self._repo.commit()

        # ── execute + settle: shielded from request cancellation, on a fresh session, time-capped ──
        outcome = await asyncio.shield(
            _execute_and_settle(
                run_id=run.id, user_id=user.id, handler=handler, validated=validated, cost=cost
            )
        )
        return outcome

    # ── helpers ──
    def _summary(self, product: Product, email: str | None) -> dict[str, Any]:
        return {
            "slug": product.slug,
            **self._english(product.content),
            "cost_credits": self._compute_cost(product.pricing),
            "active": product.is_active,
            "status": product.status,
            "runnable": lifecycle.is_runnable(product, email=email),
        }

    @staticmethod
    def _english(content: dict[str, Any] | None) -> dict[str, str]:
        slice_ = (content or {}).get("en") or {}
        return {
            "title": str(slice_.get("title", "")),
            "what": str(slice_.get("what", "")),
            "who": str(slice_.get("who", "")),
        }

    @staticmethod
    def _compute_cost(pricing: dict[str, Any] | None) -> int:
        """Server-authoritative cost in credits. Flat at MVP; metered is deferred (SPEC prefers flat)."""
        pricing = pricing or {}
        if pricing.get("type") == "flat":
            credits = int(pricing.get("credits", 0))
            if credits < 0:
                raise ValueError("invalid flat pricing")
            return credits
        raise ValueError(f"unsupported pricing type: {pricing.get('type')}")


async def _execute_and_settle(
    *, run_id: uuid.UUID, user_id: uuid.UUID, handler, validated: dict[str, Any], cost: int
) -> RunOutcome:
    """Run the handler under an overall cap, then settle on a FRESH session. NO-AUTO-REFUND (0.97.0):
    the run was charged up front and the charge is FINAL on every outcome; the settle only writes the
    status/output and NEVER credit-backs. A handler/timeout failure marks the run failed and stays charged
    (the user recovers a mistaken charge through Report a problem). Runs inside `asyncio.shield` (from the
    caller), so a request cancellation cannot strand the charge: the settle still completes on its own session.
    If the settle itself fails, the boot `sweep()` reconciles the stranded run (still without crediting back).
    """
    status, output, error = "failed", None, "generation_failed"
    try:
        # Tag the handler's llm_usage rows with the owner + this run (loose audit correlation).
        with use_request_context(user_id=user_id, session_id=run_id):
            result = await asyncio.wait_for(handler.run(validated), timeout=_HANDLER_TIMEOUT)
        status, output, error = "succeeded", result, None
    except Exception as exc:  # noqa: BLE001 — handler/timeout failure fails the run; the charge stands (no auto-refund)
        logger.warning("Product run %s failed; charge stands, marking failed: %s", run_id, exc)

    try:
        async with async_session_factory() as session:
            repo = ProductsRepository(session)
            run = await repo.get_run_by_id(run_id)
            if run is not None:
                await repo.mark_completed(run, status=status, output=output, error=error)
            await session.commit()
    except Exception:  # noqa: BLE001 — the boot sweep is the backstop if the settle itself fails
        logger.exception("Product run %s settle failed; boot sweep will reconcile", run_id)

    return RunOutcome(run_id=run_id, status=status, cost_credits=cost, output=output, error=error)


async def sweep() -> None:
    """Boot recovery: resolve any run stuck in 'running' past the cap (a crashed/killed run) to a terminal
    failed state. NO-AUTO-REFUND (0.97.0): a stranded charged run stays charged; the sweep does not credit-back.
    """
    cutoff = _now() - timedelta(minutes=_STRANDED_AFTER_MINUTES)
    async with async_session_factory() as session:
        repo = ProductsRepository(session)
        stranded = await repo.list_stranded_runs(older_than=cutoff)
        if not stranded:
            return
        for run in stranded:
            run.status = "failed"
            run.error = "stranded"
            run.completed_at = _now()
        await session.flush()
        await session.commit()
        logger.info("Products boot sweep recovered %d stranded run(s)", len(stranded))
