"""Pydantic v2 request/response models for the Operator Dashboard (every field capped; extra forbidden).

Operator chrome is internal; lead CONTENT is returned verbatim. The operator's private note is capped +
sanitised in the service and rendered as plain text in /admin.
"""

from __future__ import annotations

import urllib.parse
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

NotesText = Annotated[str, StringConstraints(max_length=4000, strip_whitespace=True)]
ProductStatus = Literal["draft", "coming_soon", "beta", "live", "maintenance"]
MessageText = Annotated[str, StringConstraints(max_length=500, strip_whitespace=True)]
_MAX_SOCIAL_URL = 300


def _validate_social_url(value: str | None) -> str | None:
    """A social link is an absolute http(s) URL or empty/null (to clear). Reject any other scheme: the
    footer renders the value as an `href`, so `javascript:`/`data:`/`mailto:` would be an injection vector.
    Empty/whitespace clears the link (stored null); a non-empty value is kept verbatim (URLs keep hyphens,
    so they are never run through the de-dash pass)."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > _MAX_SOCIAL_URL:
        raise ValueError(f"A social link must be {_MAX_SOCIAL_URL} characters or fewer.")
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("A social link must be a full http or https URL.")
    return value


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WhoamiResponse(BaseModel):
    email: str
    is_operator: bool = True


# ── leads pipeline (a client list, grouped by email) ──
class TranscriptMessage(BaseModel):
    role: str
    content: str
    sequence: int


class ClientDiagnostic(BaseModel):
    session_id: str
    created_at: datetime
    contacted: bool
    flagged: bool = False  # the moderation pass flagged this diagnostic as illegal (verdict stays hidden)
    business_label: str


class ClientSummary(BaseModel):
    email: str
    latest_at: datetime
    diagnostic_count: int
    contacted_count: int
    flagged_count: int = 0
    business_label: str
    diagnostics: list[ClientDiagnostic]


class ClientsListResponse(BaseModel):
    clients: list[ClientSummary]
    has_more: bool = False


class LeadSessionView(BaseModel):
    session_id: str
    created_at: datetime
    report_md: str | None = None
    shared_memory: dict[str, Any]
    transcript: list[TranscriptMessage]
    email: str | None = None
    wish_box: str | None = None
    flagged: bool = False  # moderation flagged this session as illegal; verdict is still not surfaced


class LeadDetailResponse(BaseModel):
    session: LeadSessionView
    contacted: bool = False
    notes: str | None = None


class LeadPatch(_Strict):
    contacted: bool | None = None
    notes: NotesText | None = None


class LeadUpdateResponse(BaseModel):
    session_id: str
    contacted: bool
    notes: str | None = None


# ── analytics ──
class TopupsAnalytics(BaseModel):
    count: int
    credits_total: int


class ConsumptionAnalytics(BaseModel):
    credits_total: int


class ProductRunCount(BaseModel):
    product_id: str
    status: str
    count: int


class AnalyticsResponse(BaseModel):
    from_date: datetime
    to_date: datetime
    revenue_cents: int  # total euro received = one-time top-ups + subscription payments
    revenue_topups_cents: int  # one-time top-ups
    revenue_subscriptions_cents: int  # subscription activations + renewals
    topups: TopupsAnalytics
    consumption: ConsumptionAnalytics
    runs: list[ProductRunCount]
    active_users: int  # distinct accounts active in the window; the dashboard labels this "Active in window"


# ── accounts view (point-in-time account base + a moderatable list) ──
class AccountMetricsResponse(BaseModel):
    total_users: int
    active_subscriptions: int
    unsubscribed_users: int
    blocked_accounts: int
    deleted_accounts: int


class AccountSummary(BaseModel):
    user_id: str
    email: str
    name: str | None = None
    subscription_status: str  # active | past_due | canceled | incomplete | none
    is_active: bool
    is_operator: bool = False
    created_at: datetime
    last_login_at: datetime | None = None


class AccountsListResponse(BaseModel):
    accounts: list[AccountSummary]
    has_more: bool = False


# ── product match recompute (manual fallback re-scoring; no LLM, no tokens) ──
class RecomputeMatchesResponse(BaseModel):
    recomputed: int


# ── operator free-credit grant (a bounded positive ledger adjustment, not an auto-on-registration grant) ──
class GrantCreditsRequest(_Strict):
    user_email: EmailStr | None = None
    user_id: Annotated[str, StringConstraints(max_length=64)] | None = None
    credits: int = Field(ge=1)


class GrantCreditsResponse(BaseModel):
    user_id: str
    credits_granted: int
    balance: int


# ── product lifecycle (operator-managed status / beta allowlist / client messages; content stays in seeds) ──
class LifecycleMessage(BaseModel):
    """An operator-written client-facing message (optional)."""

    en: str | None = None


class LifecycleMessagePatch(_Strict):
    en: MessageText | None = None


class AdminProductSummary(BaseModel):
    slug: str
    title: str  # operator chrome is English; the en title
    status: ProductStatus
    cost_credits: int
    is_active: bool
    beta_count: int  # number of allowlisted tester emails
    run_count: int  # lifetime product_runs for this product


class AdminProductsListResponse(BaseModel):
    products: list[AdminProductSummary]


class AdminProductDetail(BaseModel):
    slug: str
    title: str
    what: str
    who: str
    cost_credits: int
    is_active: bool
    status: ProductStatus
    beta_emails: list[str]
    coming_soon_message: LifecycleMessage
    maintenance_message: LifecycleMessage


class AdminProductUpdateRequest(_Strict):
    status: ProductStatus | None = None
    beta_emails: list[EmailStr] | None = Field(default=None, max_length=50)
    coming_soon_message: LifecycleMessagePatch | None = None
    maintenance_message: LifecycleMessagePatch | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> "AdminProductUpdateRequest":
        if (
            self.status is None
            and self.beta_emails is None
            and self.coming_soon_message is None
            and self.maintenance_message is None
        ):
            raise ValueError("provide at least one field to update")
        return self


# ── site settings (operator-managed announcement + maintenance toggles, stored in app_settings) ──
class SiteMessage(BaseModel):
    """An operator-written site-wide message (optional)."""

    en: str | None = None


class SiteMessagePatch(_Strict):
    en: MessageText | None = None


class SiteFlagOut(BaseModel):
    active: bool = False
    message: SiteMessage = Field(default_factory=SiteMessage)


# ── feedback knobs (operator-tunable, ride on the same settings surface as the site toggles) ──
class FeedbackEmailNotify(BaseModel):
    """Per-kind operator email notifications for the feedback channel."""

    feedback: bool = True
    problem: bool = True


class FeedbackEmailNotifyPatch(_Strict):
    feedback: bool | None = None
    problem: bool | None = None


# ── footer social links (operator-managed, ride the same settings surface; stored in site_social) ──
class SiteSocial(BaseModel):
    """The footer's social links; each an http(s) URL or null. An empty one is not rendered."""

    facebook: str | None = None
    x: str | None = None
    linkedin: str | None = None


class SiteSocialPatch(_Strict):
    """A partial social update: an omitted key is left unchanged; an empty/null one clears that link.
    The service distinguishes the two via `model_fields_set`, so a cleared key must be sent explicitly."""

    facebook: str | None = None
    x: str | None = None
    linkedin: str | None = None

    @field_validator("facebook", "x", "linkedin")
    @classmethod
    def _clean(cls, value: str | None) -> str | None:
        return _validate_social_url(value)


# ── emergency LLM guard (operator-only; reuses the existing app_settings rows, never on the public read) ──
class LlmGuard(BaseModel):
    """The daily AI-spend ceiling (euro cents) + the stop-all-model-calls kill-switch."""

    daily_budget_cents: int = 5000
    kill_switch: bool = False


class LlmGuardPatch(_Strict):
    daily_budget_cents: int | None = Field(default=None, ge=100, le=1_000_000)
    kill_switch: bool | None = None


class SiteSettingsResponse(BaseModel):
    announcement: SiteFlagOut
    maintenance: SiteFlagOut
    feedback_email_notify: FeedbackEmailNotify = Field(default_factory=FeedbackEmailNotify)
    social: SiteSocial = Field(default_factory=SiteSocial)
    llm: LlmGuard = Field(default_factory=LlmGuard)


class SiteSettingsUpdateRequest(_Strict):
    announcement_active: bool | None = None
    announcement_message: SiteMessagePatch | None = None
    maintenance_active: bool | None = None
    maintenance_message: SiteMessagePatch | None = None
    feedback_email_notify: FeedbackEmailNotifyPatch | None = None
    social: SiteSocialPatch | None = None
    llm: LlmGuardPatch | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> "SiteSettingsUpdateRequest":
        if (
            self.announcement_active is None
            and self.announcement_message is None
            and self.maintenance_active is None
            and self.maintenance_message is None
            and self.feedback_email_notify is None
            and self.social is None
            and self.llm is None
        ):
            raise ValueError("provide at least one field to update")
        return self


# ── feedback inbox (client feedback + problem reports; read + acknowledge) ──
class FeedbackItem(BaseModel):
    id: str
    kind: Literal["feedback", "problem"]
    product_slug: str
    product_title: str  # operator chrome English; falls back to the slug if the product row is gone
    client_email: str | None = None
    useful: bool | None = None  # only present on feedback
    message: str  # the client's words, verbatim
    viewed: bool
    created_at: datetime


class FeedbackListResponse(BaseModel):
    items: list[FeedbackItem]
    unviewed_count: int  # total unviewed across all items (drives the nav badge), independent of the page/filter
    has_more: bool = False


class FeedbackViewedRequest(_Strict):
    viewed: bool


class FeedbackViewedResponse(BaseModel):
    id: str
    viewed: bool
    viewed_at: datetime | None = None


# ── account moderation (deactivate / reactivate; the abuse takedown) ──
class DeactivateUserRequest(_Strict):
    user_email: EmailStr | None = None
    user_id: Annotated[str, StringConstraints(max_length=64)] | None = None
    reason: Annotated[str, StringConstraints(max_length=500, strip_whitespace=True)] | None = None


class ReactivateUserRequest(_Strict):
    user_email: EmailStr | None = None
    user_id: Annotated[str, StringConstraints(max_length=64)] | None = None


class UserModerationResponse(BaseModel):
    user_id: str
    email: str
    is_active: bool
    subscription_cancelled: bool = False
