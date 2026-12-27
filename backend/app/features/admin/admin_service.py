"""Operator Dashboard business logic. Read-mostly; composes existing repositories.

Writes only the leads overlay (a `contacted` flag + one editable note) and account-moderation flags.
Never touches the credit ledger directly (the free-credit grant delegates to the credits service) or eIDAS
evidence. The operator's private note is sanitised (plain text, internal). Pricing + diagnostic-window
settings live in app_settings with safe code defaults and are seeded/changed by migration, not edited here.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.agents.hard_rules import dedash
from app.config import get_settings
from app.core.exceptions import NotFoundException, ValidationException
from app.core.llm_budget import reset_guard_cache
from app.core.maintenance import reset_maintenance_cache
from app.core.sanitize import sanitize_text
from app.features.admin import admin_schemas as s
from app.features.admin.admin_emails import (
    send_account_deactivated_email,
    send_account_reactivated_email,
)
from app.features.admin.admin_repository import AdminRepository
from app.features.credits.credits_service import CreditsService
from app.features.feedback.feedback_repository import FeedbackRepository
from app.features.matching.matching_service import MatchingService

logger = logging.getLogger(__name__)

_MAX_WINDOW_DAYS = 366
_DEFAULT_WINDOW_DAYS = 30
_GRANT_CAP_KEY = "aiagreements_admin_grant_max_credits"
_DEFAULT_GRANT_CAP = 100
_MAX_BETA_TESTERS = 50
_MAX_SITE_MESSAGE = 500
_ANNOUNCEMENT_KEY = "site_announcement"
_MAINTENANCE_KEY = "site_maintenance"
_FEEDBACK_NOTIFY_KEY = "feedback_email_notify"
_SOCIAL_KEY = "site_social"
_SOCIAL_FIELDS = ("facebook", "x", "linkedin")
_LLM_BUDGET_KEY = "llm_daily_budget_cents"
_LLM_KILL_KEY = "llm_kill_switch"
_MAX_ACCOUNT_SEARCH = 254


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    """Treat a tz-naive bound (a date string with no offset) as UTC, so comparisons never mix naive+aware."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _int_setting(value: object, default: int) -> int:
    """Read an int from the JSONB store, falling back ONLY when missing/non-int (a stored 0 stays 0)."""
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _flat_credits(pricing: dict[str, Any] | None) -> int:
    """The product's flat credit price (admin view; the run path is the source of truth via _compute_cost)."""
    pricing = pricing or {}
    return int(pricing.get("credits", 0)) if pricing.get("type") == "flat" else 0


def _en(content: dict[str, Any] | None, field: str) -> str:
    """The English copy for the operator chrome (single-language admin)."""
    return str((((content or {}).get("en")) or {}).get(field, ""))


def _clean_message(text: str | None) -> str | None:
    """Sanitise + de-dash an operator-written client-facing message; an empty result clears that side."""
    if text is None:
        return None
    return dedash(sanitize_text(text)) or None


def _business_label(shared_memory: dict[str, Any] | None, email: str | None) -> str:
    """A calm one-line label for the pipeline list, derived from the agents' business picture."""
    sm = shared_memory or {}
    topics = sm.get("topics") or {}
    for key in ("business", "company", "what_they_do", "activity", "sector", "industry", "offer"):
        value = topics.get(key)
        if value:
            return str(value)[:120]
    for value in topics.values():
        if value:
            return str(value)[:120]
    for key in ("summary", "one_liner", "business_label"):
        value = sm.get(key)
        if value:
            return str(value)[:120]
    return email or "(no business picture yet)"


class AdminService:
    def __init__(
        self,
        repository: AdminRepository,
        *,
        matching: MatchingService,
        credits: CreditsService,
        feedback: FeedbackRepository,
    ) -> None:
        self._repo = repository
        self._matching = matching
        self._credits = credits
        self._feedback = feedback

    # ── leads pipeline (a client list, grouped by email) ──
    async def list_leads(
        self, *, limit: int, offset: int, flagged_only: bool = False
    ) -> s.ClientsListResponse:
        rows = await self._repo.list_completed_with_lead()  # newest-first
        groups: dict[str, list[tuple[Any, Any, str | None]]] = {}
        for session, lead, user_email in rows:
            email = session.email or user_email
            if not email:
                continue
            groups.setdefault(email.strip().lower(), []).append((session, lead, user_email))

        clients: list[s.ClientSummary] = []
        for items in groups.values():
            latest_session, _latest_lead, latest_user_email = items[0]  # rows are newest-first
            email = latest_session.email or latest_user_email or ""
            diagnostics = [
                s.ClientDiagnostic(
                    session_id=str(sess.id),
                    created_at=sess.created_at,
                    contacted=bool(lead.contacted) if lead else False,
                    flagged=sess.moderation_flag is not None,
                    business_label=_business_label(sess.shared_memory, email),
                )
                for sess, lead, _ue in items
            ]
            flagged_count = sum(1 for d in diagnostics if d.flagged)
            # ?flagged=true narrows to clients with at least one flagged diagnostic, while still showing all
            # of that client's diagnostics (the per-diagnostic `flagged` marker identifies which one).
            if flagged_only and flagged_count == 0:
                continue
            clients.append(
                s.ClientSummary(
                    email=email,
                    latest_at=latest_session.created_at,
                    diagnostic_count=len(items),
                    contacted_count=sum(1 for d in diagnostics if d.contacted),
                    flagged_count=flagged_count,
                    business_label=_business_label(latest_session.shared_memory, email),
                    diagnostics=diagnostics,
                )
            )
        clients.sort(key=lambda c: c.latest_at, reverse=True)
        page = clients[offset : offset + limit]
        has_more = offset + limit < len(clients)
        return s.ClientsListResponse(clients=page, has_more=has_more)

    async def get_lead_detail(self, session_id: uuid.UUID) -> s.LeadDetailResponse:
        session = await self._repo.get_session_with_messages(session_id)
        if session is None or session.status != "completed":
            raise NotFoundException("No such lead")
        lead = await self._repo.get_lead_by_session(session_id)
        email = session.email
        if email is None and session.user_id is not None:
            user = await self._repo.get_user_by_id(session.user_id)
            email = user.email if user else None
        return s.LeadDetailResponse(
            session=s.LeadSessionView(
                session_id=str(session.id),
                created_at=session.created_at,
                report_md=session.report_md,
                shared_memory=session.shared_memory or {},
                transcript=[
                    s.TranscriptMessage(role=m.role, content=m.content, sequence=m.sequence)
                    for m in session.messages
                ],
                email=email,
                wish_box=session.wish_box,
                flagged=session.moderation_flag is not None,
            ),
            contacted=bool(lead.contacted) if lead else False,
            notes=lead.notes if lead else None,
        )

    async def update_lead(self, session_id: uuid.UUID, patch: s.LeadPatch) -> s.LeadUpdateResponse:
        session = await self._repo.get_session(session_id)
        if session is None or session.status != "completed":
            raise NotFoundException("No such lead")
        lead = await self._repo.get_or_create_lead(session_id)
        if patch.contacted is not None:
            lead.contacted = patch.contacted
        if patch.notes is not None:
            lead.notes = sanitize_text(patch.notes) or None  # an empty string clears the note
        await self._repo.flush()
        return s.LeadUpdateResponse(
            session_id=str(session_id), contacted=lead.contacted, notes=lead.notes
        )

    async def delete_lead(self, session_id: uuid.UUID) -> None:
        session = await self._repo.get_session(session_id)
        owner_id = session.user_id if session is not None else None
        deleted = await self._repo.delete_session(session_id)  # lead + messages cascade
        if not deleted:
            raise NotFoundException("No such lead")
        if owner_id is not None:
            # Keep the client's product matches honest after the operator erases his diagnostic (clear
            # if none remain, else re-score). Same session, no LLM. Best-effort: the erase still stands.
            from app.features.matching.matching_service import refresh_matches_after_delete

            try:
                await refresh_matches_after_delete(self._repo.session, owner_id)
            except Exception as exc:  # noqa: BLE001 — the erase is the contract, not the reconcile
                logger.warning("Match reconcile after lead erase failed for %s: %s", owner_id, exc)

    # ── operator free-credit grant (a bounded positive ledger adjustment; never the ledger directly) ──
    async def grant_free_credits(self, data: s.GrantCreditsRequest) -> s.GrantCreditsResponse:
        if (data.user_email is None) == (data.user_id is None):
            raise ValidationException("Provide exactly one of user_email or user_id")
        cap = _int_setting(await self._repo.get_setting(_GRANT_CAP_KEY), _DEFAULT_GRANT_CAP)
        if data.credits < 1 or data.credits > cap:
            raise ValidationException(f"A grant must be between 1 and {cap} credits")

        if data.user_id is not None:
            try:
                user = await self._repo.get_user_by_id(uuid.UUID(data.user_id))
            except (ValueError, TypeError):
                raise ValidationException("Invalid user id")
        else:
            user = await self._repo.get_user_by_email(str(data.user_email))
        if user is None:
            raise NotFoundException("No such user")

        await self._credits.adjust(
            user.id,
            credits=data.credits,
            description="operator free-credit grant",
            idempotency_key=uuid.uuid4().hex,
        )
        balance = await self._credits.get_balance(user.id)
        return s.GrantCreditsResponse(user_id=str(user.id), credits_granted=data.credits, balance=balance)

    # ── account moderation (deactivate / reactivate; the abuse takedown) ──
    async def _resolve_user(self, *, user_email: object, user_id: object):
        if (user_email is None) == (user_id is None):
            raise ValidationException("Provide exactly one of user_email or user_id")
        if user_id is not None:
            try:
                user = await self._repo.get_user_by_id(uuid.UUID(str(user_id)))
            except (ValueError, TypeError):
                raise ValidationException("Invalid user id")
        else:
            user = await self._repo.get_user_by_email(str(user_email))
        if user is None:
            raise NotFoundException("No such user")
        return user

    async def deactivate_user(
        self, data: s.DeactivateUserRequest, *, operator_id: uuid.UUID
    ) -> s.UserModerationResponse:
        user = await self._resolve_user(user_email=data.user_email, user_id=data.user_id)
        if user.id == operator_id:
            raise ValidationException("You cannot deactivate your own account")
        if user.email.strip().lower() in get_settings().admin_email_list:
            raise ValidationException("You cannot deactivate an operator account")
        cancelled = False
        if user.is_active:  # idempotent: a second deactivate is a clean no-op
            user.is_active = False
            user.deactivated_at = _now()
            user.deactivated_reason = data.reason
            await self._repo.flush()
            cancelled = await self._credits.cancel_active_subscription(user.id)
            await send_account_deactivated_email(to=user.email)  # best-effort
        return s.UserModerationResponse(
            user_id=str(user.id), email=user.email, is_active=False, subscription_cancelled=cancelled
        )

    async def reactivate_user(self, data: s.ReactivateUserRequest) -> s.UserModerationResponse:
        user = await self._resolve_user(user_email=data.user_email, user_id=data.user_id)
        if not user.is_active:  # idempotent
            user.is_active = True
            user.deactivated_at = None
            user.deactivated_reason = None
            await self._repo.flush()
            await send_account_reactivated_email(to=user.email)  # best-effort
        return s.UserModerationResponse(user_id=str(user.id), email=user.email, is_active=True)

    # ── site settings (operator-managed announcement + maintenance; stored in app_settings, no migration) ──
    async def get_site_settings(self) -> s.SiteSettingsResponse:
        announcement = await self._repo.get_setting(_ANNOUNCEMENT_KEY)
        maintenance = await self._repo.get_setting(_MAINTENANCE_KEY)
        notify = await self._repo.get_setting(_FEEDBACK_NOTIFY_KEY)
        social = await self._repo.get_setting(_SOCIAL_KEY)
        budget = await self._repo.get_setting(_LLM_BUDGET_KEY)
        kill = await self._repo.get_setting(_LLM_KILL_KEY)
        return s.SiteSettingsResponse(
            announcement=self._site_flag(announcement),
            maintenance=self._site_flag(maintenance),
            feedback_email_notify=self._notify(notify),
            social=self._social(social),
            llm=self._llm(budget, kill),
        )

    async def update_site_settings(self, data: s.SiteSettingsUpdateRequest) -> s.SiteSettingsResponse:
        if data.announcement_active is not None or data.announcement_message is not None:
            await self._write_site_flag(_ANNOUNCEMENT_KEY, data.announcement_active, data.announcement_message)
        if data.maintenance_active is not None or data.maintenance_message is not None:
            await self._write_site_flag(_MAINTENANCE_KEY, data.maintenance_active, data.maintenance_message)
        if data.feedback_email_notify is not None:
            current = await self._repo.get_setting(_FEEDBACK_NOTIFY_KEY)
            notify = dict(current) if isinstance(current, dict) else {}
            if data.feedback_email_notify.feedback is not None:
                notify["feedback"] = data.feedback_email_notify.feedback
            if data.feedback_email_notify.problem is not None:
                notify["problem"] = data.feedback_email_notify.problem
            notify.setdefault("feedback", True)
            notify.setdefault("problem", True)
            await self._repo.set_setting(_FEEDBACK_NOTIFY_KEY, notify)
        if data.social is not None:
            await self._write_social(data.social)
        llm_changed = await self._write_llm(data.llm) if data.llm is not None else False
        reset_maintenance_cache()  # best-effort: clear the cache so the change is seen promptly (TTL otherwise)
        if llm_changed:
            reset_guard_cache()  # same: the budget/kill-switch change takes effect within seconds, not the 15s TTL
        return await self.get_site_settings()

    async def _write_social(self, patch: s.SiteSocialPatch) -> None:
        current = await self._repo.get_setting(_SOCIAL_KEY)
        social: dict[str, Any] = dict(current) if isinstance(current, dict) else {}
        for field in _SOCIAL_FIELDS:
            if field in patch.model_fields_set:  # only an explicitly-sent key is touched
                value = getattr(patch, field)
                social[field] = value if isinstance(value, str) and value else None
            social.setdefault(field, None)
        await self._repo.set_setting(_SOCIAL_KEY, social)

    async def _write_llm(self, patch: s.LlmGuardPatch) -> bool:
        changed = False
        if patch.daily_budget_cents is not None:
            await self._repo.set_setting(_LLM_BUDGET_KEY, patch.daily_budget_cents)
            changed = True
        if patch.kill_switch is not None:
            await self._repo.set_setting(_LLM_KILL_KEY, patch.kill_switch)
            changed = True
        return changed

    @staticmethod
    def _notify(raw: Any) -> s.FeedbackEmailNotify:
        raw = raw if isinstance(raw, dict) else {}
        return s.FeedbackEmailNotify(
            feedback=bool(raw.get("feedback", True)), problem=bool(raw.get("problem", True))
        )

    @staticmethod
    def _social(raw: Any) -> s.SiteSocial:
        raw = raw if isinstance(raw, dict) else {}

        def _url(value: Any) -> str | None:
            return value if isinstance(value, str) and value.strip() else None

        return s.SiteSocial(
            facebook=_url(raw.get("facebook")), x=_url(raw.get("x")), linkedin=_url(raw.get("linkedin"))
        )

    @staticmethod
    def _llm(budget: Any, kill: Any) -> s.LlmGuard:
        cents = int(budget) if isinstance(budget, int) and not isinstance(budget, bool) else get_settings().llm_daily_budget_cents
        return s.LlmGuard(daily_budget_cents=cents, kill_switch=kill is True)

    # ── feedback inbox (client feedback + problem reports; read + acknowledge) ──
    async def list_feedback(
        self, *, limit: int, offset: int, kind: str | None, unviewed: bool
    ) -> s.FeedbackListResponse:
        rows = await self._feedback.list_feedback(limit=limit, offset=offset, kind=kind, unviewed=unviewed)
        has_more = len(rows) > limit
        items = [
            s.FeedbackItem(
                id=str(fb.id),
                kind=fb.kind,
                product_slug=fb.product_slug,
                product_title=(_en(product.content, "title") if product else "") or fb.product_slug,
                client_email=email,
                useful=fb.useful,
                message=fb.message,
                viewed=fb.viewed,
                created_at=fb.created_at,
            )
            for fb, product, email in rows[:limit]
        ]
        unviewed_count = await self._feedback.count_unviewed()
        return s.FeedbackListResponse(items=items, unviewed_count=unviewed_count, has_more=has_more)

    async def mark_feedback_viewed(
        self, feedback_id: uuid.UUID, viewed: bool
    ) -> s.FeedbackViewedResponse:
        feedback = await self._feedback.get_by_id(feedback_id)
        if feedback is None:
            raise NotFoundException("No such feedback")
        await self._feedback.mark_viewed(feedback, viewed=viewed)
        return s.FeedbackViewedResponse(
            id=str(feedback.id), viewed=feedback.viewed, viewed_at=feedback.viewed_at
        )

    async def _write_site_flag(
        self, key: str, active: bool | None, message: "s.SiteMessagePatch | None"
    ) -> None:
        current = await self._repo.get_setting(key)
        flag: dict[str, Any] = dict(current) if isinstance(current, dict) else {}
        if active is not None:
            flag["active"] = active
        if message is not None and message.en is not None:
            stored = flag.get("message")
            slot = {k: v for k, v in stored.items() if isinstance(v, str) and v} if isinstance(stored, dict) else {}
            cleaned = _clean_message(message.en)
            if cleaned and len(cleaned) > _MAX_SITE_MESSAGE:
                raise ValidationException("The message is too long.")
            if cleaned:
                slot["en"] = cleaned
            else:
                slot.pop("en", None)
            flag["message"] = slot
        flag.setdefault("active", False)
        flag.setdefault("message", {})
        await self._repo.set_setting(key, flag)

    @staticmethod
    def _site_flag(raw: Any) -> s.SiteFlagOut:
        raw = raw if isinstance(raw, dict) else {}
        message = raw.get("message") if isinstance(raw.get("message"), dict) else {}
        return s.SiteFlagOut(
            active=bool(raw.get("active")),
            message=s.SiteMessage(en=message.get("en")),
        )

    # ── analytics (read-only aggregates over a capped window) ──
    async def analytics(self, *, date_from: datetime | None, date_to: datetime | None) -> s.AnalyticsResponse:
        frm, to = self._resolve_window(date_from, date_to)
        topup_revenue, subscription_revenue = await self._repo.revenue_breakdown_cents(date_from=frm, date_to=to)
        topup_count, topup_credits = await self._repo.topups(date_from=frm, date_to=to)
        consumption = await self._repo.consumption_credits(date_from=frm, date_to=to)
        runs = await self._repo.product_run_counts(date_from=frm, date_to=to)
        active = await self._repo.active_user_count(date_from=frm, date_to=to)
        return s.AnalyticsResponse(
            from_date=frm,
            to_date=to,
            revenue_cents=topup_revenue + subscription_revenue,
            revenue_topups_cents=topup_revenue,
            revenue_subscriptions_cents=subscription_revenue,
            topups=s.TopupsAnalytics(count=topup_count, credits_total=topup_credits),
            consumption=s.ConsumptionAnalytics(credits_total=consumption),
            runs=[s.ProductRunCount(product_id=str(pid), status=st, count=c) for pid, st, c in runs],
            active_users=active,
        )

    @staticmethod
    def _resolve_window(date_from: datetime | None, date_to: datetime | None) -> tuple[datetime, datetime]:
        to = _ensure_utc(date_to) or _now()
        frm = _ensure_utc(date_from) or (to - timedelta(days=_DEFAULT_WINDOW_DAYS))
        if frm > to:
            raise ValidationException("from must be on or before to")
        if (to - frm) > timedelta(days=_MAX_WINDOW_DAYS):
            raise ValidationException("the analytics window may not exceed 366 days")
        return frm, to

    # ── accounts view (point-in-time account base + a searchable, moderatable list) ──
    async def account_metrics(self) -> s.AccountMetricsResponse:
        return s.AccountMetricsResponse(**await self._repo.account_metrics())

    async def list_accounts(
        self, *, search: str | None, status_filter: str, limit: int, offset: int
    ) -> s.AccountsListResponse:
        term = (search or "").strip()[:_MAX_ACCOUNT_SEARCH] or None
        rows, has_more = await self._repo.list_accounts(
            search=term, status=status_filter, limit=limit, offset=offset
        )
        accounts = [
            s.AccountSummary(
                user_id=str(user.id),
                email=user.email,
                name=user.name,
                subscription_status=sub_status or "none",
                is_active=user.is_active,
                is_operator=user.is_operator,
                created_at=user.created_at,
                last_login_at=user.last_login_at,
            )
            for user, sub_status in rows
        ]
        return s.AccountsListResponse(accounts=accounts, has_more=has_more)

    # ── product match recompute (manual fallback re-scoring; no LLM, no tokens) ──
    async def recompute_matches(self) -> s.RecomputeMatchesResponse:
        """Manual fallback: re-score every stored profile against every active product (no tokens)."""
        count = await self._matching.recompute_all()
        return s.RecomputeMatchesResponse(recomputed=count)

    # ── product lifecycle (operator-managed status / beta allowlist / client messages; never content/pricing) ──
    async def list_products(self) -> s.AdminProductsListResponse:
        rows = await self._repo.list_products_with_run_counts()
        return s.AdminProductsListResponse(
            products=[
                s.AdminProductSummary(
                    slug=p.slug,
                    title=_en(p.content, "title"),
                    status=p.status,
                    cost_credits=_flat_credits(p.pricing),
                    is_active=p.is_active,
                    beta_count=len(p.beta_emails or []),
                    run_count=run_count,
                )
                for p, run_count in rows
            ]
        )

    async def get_product(self, slug: str) -> s.AdminProductDetail:
        product = await self._repo.get_product_by_slug(slug)
        if product is None:
            raise NotFoundException("No such product")
        return self._product_detail(product)

    async def update_product(self, slug: str, data: s.AdminProductUpdateRequest) -> s.AdminProductDetail:
        """Set status / beta allowlist / client messages. Never touches content, pricing, or input_schema."""
        product = await self._repo.get_product_by_slug(slug)
        if product is None:
            raise NotFoundException("No such product")

        if data.status is not None:
            product.status = data.status
        if data.beta_emails is not None:
            seen: set[str] = set()
            normalised: list[str] = []
            for email in data.beta_emails:  # EmailStr-validated; normalise lower/trim/dedupe, keep order
                value = str(email).strip().lower()
                if value and value not in seen:
                    seen.add(value)
                    normalised.append(value)
            product.beta_emails = normalised  # reassign (JSONB change-tracking needs a new object)

        if data.coming_soon_message is not None or data.maintenance_message is not None:
            messages = dict(product.lifecycle_messages or {})
            if data.coming_soon_message is not None:
                messages["coming_soon"] = self._merge_slot(
                    messages.get("coming_soon"), data.coming_soon_message
                )
            if data.maintenance_message is not None:
                messages["maintenance"] = self._merge_slot(
                    messages.get("maintenance"), data.maintenance_message
                )
            product.lifecycle_messages = {k: v for k, v in messages.items() if v}  # drop empty slots

        await self._repo.flush()
        return self._product_detail(product)

    @staticmethod
    def _merge_slot(current: dict[str, Any] | None, patch: s.LifecycleMessagePatch) -> dict[str, str]:
        """Merge an {en?} message patch into the stored slot: a provided message is set (sanitised +
        de-dashed) or, if it sanitises to empty, cleared; an omitted message (None) is left untouched."""
        slot = {k: v for k, v in (current or {}).items() if isinstance(v, str) and v}
        if patch.en is not None:
            cleaned = _clean_message(patch.en)
            if cleaned:
                slot["en"] = cleaned
            else:
                slot.pop("en", None)
        return slot

    @staticmethod
    def _product_detail(product: Any) -> s.AdminProductDetail:
        messages = product.lifecycle_messages or {}
        coming_soon = messages.get("coming_soon") or {}
        maintenance = messages.get("maintenance") or {}
        return s.AdminProductDetail(
            slug=product.slug,
            title=_en(product.content, "title"),
            what=_en(product.content, "what"),
            who=_en(product.content, "who"),
            cost_credits=_flat_credits(product.pricing),
            is_active=product.is_active,
            status=product.status,
            beta_emails=list(product.beta_emails or []),
            coming_soon_message=s.LifecycleMessage(en=coming_soon.get("en")),
            maintenance_message=s.LifecycleMessage(en=maintenance.get("en")),
        )
