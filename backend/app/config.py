"""Centralised application settings (pydantic-settings); cached singleton via get_settings()."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# A dev-only convenience default — explicitly rejected in production (see the model validator below).
DEV_JWT_SECRET = "dev-insecure-change-me-please-32+chars-minimum-secret"


class Settings(BaseSettings):
    """All configuration comes from the environment (.env in dev). Never hardcode secrets."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ── App ──
    app_name: str = "Agorem"
    environment: Literal["development", "test", "production"] = "development"
    frontend_origin: str = "http://localhost:5173"
    # The current version of the Terms + Privacy Policy. Stamped onto a user's consent record when they
    # accept, so we know which version each account agreed to. Bump when the legal text materially changes.
    terms_version: str = "2026-06-14"

    # ── Database / cache ──
    database_url: str = "postgresql+asyncpg://localhost/agorem"
    redis_url: str | None = None  # None → in-memory rate-limit/budget fallback (dev only)
    # Number of worker processes the server runs with (the conventional uvicorn/gunicorn env var). The LLM
    # spend cap, rate limits, report cap, and SSE bus are per-process, so >1 worker WITHOUT Redis silently
    # multiplies the spend/abuse ceilings and breaks SSE delivery. The boot guard (main.lifespan) refuses
    # to start in that combination; set REDIS_URL before scaling past one worker.
    web_concurrency: int = 1

    # ── Auth / sessions ──
    jwt_secret: str = DEV_JWT_SECRET
    session_ttl_days: int = 30
    otp_ttl_minutes: int = 10  # login + diagnostic codes share this TTL
    otp_max_attempts: int = 5
    agreement_sign_ttl_days: int = 14  # how long a sign link stays valid after issue
    # ── AI (Anthropic only) ──
    # Two auth backends, one entry point (app/core/claude_client.py):
    #   api          — production: direct Anthropic API, billed against ANTHROPIC_API_KEY
    #   subscription — local dev: claude-agent-sdk → the logged-in `claude` CLI (Pro/Max credits, no API spend)
    claude_auth_mode: Literal["api", "subscription"] = "api"
    anthropic_api_key: str = ""                 # required when claude_auth_mode="api"
    # Same model string is used in BOTH auth modes; only the billing transport differs.
    content_model: str = "claude-sonnet-4-6"   # AI Agreements reading nodes (extractor/verifier/writer) — the high-stakes flagship stays on Sonnet
    evaluator_model: str = "claude-sonnet-4-6"  # AI Agreements evaluator (the contract judgement); may move to a stronger model later
    moderation_model: str = "claude-haiku-4-5-20251001"  # one cheap garbage/illegal screen on the final picture
    knowledge_answer_model: str = "claude-haiku-4-5-20251001"  # Knowledge Assistant answerer (cheap, frequent action)
    diagnostic_model: str = "claude-haiku-4-5-20251001"  # diagnostic interviewer + product matcher (a free product; closed-set match, proven 4/4 on Haiku 2026-06-20)
    invoices_vision_model: str = "claude-haiku-4-5"  # Invoices to Spreadsheet vision read (cheap and vision-capable, for a high-volume daily tool)
    llm_daily_budget_cents: int = 5000          # global daily LLM-spend kill-switch (€50) — api mode only
    llm_max_output_tokens: int = 2048           # per-call cap

    # ── Embeddings (OpenAI — retrieval only; the ONE non-Anthropic AI) ──
    # Used solely to embed the Knowledge Assistant's sources + questions for pgvector retrieval, never to
    # generate or reason. api-billed in dev + prod (no subscription path for embeddings); offline smokes
    # inject a FakeEmbeddings backend. Counted into the global daily LLM kill-switch + the llm_usage ledger.
    openai_api_key: str = ""                     # required where the Knowledge Assistant is enabled
    openai_embedding_model: str = "text-embedding-3-small"  # 1536-dim; must match the pgvector column

    # ── Payments (Stripe) ──
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_subscription_price_id: str = ""  # the monthly recurring Price id for the €9.99 plan (test/live)
    stripe_subscription_annual_price_id: str = ""  # the annual recurring Price id (three months free)

    # ── Email (Resend) ──
    resend_api_key: str = ""
    # Outbound transactional mail is no-reply; inbound goes to contact@agorem.app (the FAQ address).
    email_from: str = "Agorem <no-reply@agorem.app>"

    # ── Bot protection (Cloudflare Turnstile) ──
    turnstile_secret_key: str = ""  # empty in dev → verification bypassed with a warning

    # ── Operator ──
    admin_emails: str = ""  # comma-separated allowlist; see admin_email_list

    # ── Error monitoring (Sentry) ──
    # Empty disables the SDK entirely (the dev + CI + test path): no init, nothing sent, nothing to break.
    # Set it only on a deployed environment. See app/core/observability.py for the privacy-first configuration
    # and scripts/verify_sentry_backend.py for the proof that a token-bearing crash leaks nothing.
    sentry_dsn: str = ""
    sentry_release: str = ""  # e.g. the deploy commit SHA; falls back to the app version when unset
    sentry_traces_sample_rate: float = 0.2  # share of requests traced (spans); errors are always captured
    # Names the environment in Sentry when several deployments share ENVIRONMENT=production.
    # Falls back to `environment` when unset.
    sentry_environment: str = ""

    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_strong_enough(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return v

    @model_validator(mode="after")
    def _production_uses_billed_api(self) -> "Settings":
        """Fail closed: production must run the billed Anthropic API with a key.

        Subscription mode bills a personal Claude account, runs the local `claude` CLI, and
        bypasses the euro budget/kill-switch — it is local-dev only. A keyless api-mode prod
        deploy would boot green and only fail on the first user request; reject it at startup.
        """
        if self.environment == "production":
            if self.claude_auth_mode != "api":
                raise ValueError("production requires CLAUDE_AUTH_MODE=api (subscription mode is local-dev only)")
            if not self.anthropic_api_key:
                raise ValueError("production with CLAUDE_AUTH_MODE=api requires ANTHROPIC_API_KEY")
            if self.jwt_secret == DEV_JWT_SECRET:
                raise ValueError("production requires a non-default JWT_SECRET (the dev fallback is public in source)")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def admin_email_list(self) -> list[str]:
        return [e.strip().lower() for e in self.admin_emails.split(",") if e.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide Settings singleton."""
    return Settings()
