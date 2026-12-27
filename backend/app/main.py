"""FastAPI application factory: lifespan, middleware, error handlers, health checks, feature routers."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from app.config import get_settings
from app.core import jobs
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.observability import init_sentry
from app.core.rate_limit import limiter, rate_limit_exceeded_handler
from app.core.security_headers import SecurityHeadersMiddleware
from app.db.session import engine
from app.features.admin.admin_routes import router as admin_router
from app.features.agreements.agreements_account_routes import router as agreements_account_router
from app.features.agreements.agreements_routes import router as agreements_router
from app.features.ai_agreements import ai_agreements_service
from app.features.ai_agreements.ai_agreements_routes import router as ai_agreements_router
from app.features.auth.account_routes import router as account_router
from app.features.auth.auth_routes import router as auth_router
from app.features.credits.credits_routes import router as credits_router
from app.features.diagnostic import diagnostic_service
from app.features.products import products_service
from app.features.diagnostic.diagnostic_routes import router as diagnostic_router
from app.features.feedback.feedback_routes import router as feedback_router
from app.features.info.info_routes import router as info_router
from app.features.invoices_to_spreadsheet import invoices_to_spreadsheet_service
from app.features.invoices_to_spreadsheet.invoices_to_spreadsheet_routes import (
    router as invoices_to_spreadsheet_router,
)
from app.features.knowledge_assistant import knowledge_assistant_service
from app.features.knowledge_assistant.knowledge_assistant_routes import router as knowledge_assistant_router
from app.features.matching.matching_routes import router as matching_router
from app.features.pages.pages_routes import router as pages_router
from app.features.products.products_routes import router as products_router
from app.shared.schemas import HealthResponse

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: logging + zombie sweep before serving. Shutdown: dispose the engine."""
    setup_logging()
    await jobs.sweep_zombies()
    try:
        await diagnostic_service.sweep()  # recover orphaned report generations + purge stale sessions
    except Exception:  # noqa: BLE001 — a transient/unmigrated DB must not block boot or /health
        logger.exception("Diagnostic boot sweep failed; continuing")
    try:
        await products_service.sweep()  # fail any product run stranded mid-flight by a crash (no auto-refund, 0.97.0)
    except Exception:  # noqa: BLE001 — a transient/unmigrated DB must not block boot or /health
        logger.exception("Products boot sweep failed; continuing")
    try:
        await ai_agreements_service.sweep()  # resolve any contract evaluation stranded by a crash to failed (no auto-refund, 0.97.0)
    except Exception:  # noqa: BLE001 — a transient/unmigrated DB must not block boot or /health
        logger.exception("AI Agreements boot sweep failed; continuing")
    try:
        await knowledge_assistant_service.sweep()  # resolve any embed/answer stranded by a crash to failed; purge old rows (no auto-refund, 0.97.0)
    except Exception:  # noqa: BLE001 — a transient/unmigrated DB must not block boot or /health
        logger.exception("Knowledge Assistant boot sweep failed; continuing")
    try:
        await invoices_to_spreadsheet_service.sweep()  # fail any document read stranded by a crash; drop abandoned uploads (no auto-refund, 0.97.0)
    except Exception:  # noqa: BLE001 — a transient/unmigrated DB must not block boot or /health
        logger.exception("Invoices to Spreadsheet boot sweep failed; continuing")
    settings = get_settings()
    if settings.is_production and not settings.redis_url:
        if settings.web_concurrency > 1:
            raise RuntimeError(
                f"Refusing to boot: WEB_CONCURRENCY={settings.web_concurrency} in production without REDIS_URL. "
                "The LLM spend cap, rate limits, and report cap are per-process and the SSE event bus is "
                "in-process, so multiple workers would multiply the spend/abuse ceilings and break the live "
                "report stream. Run exactly ONE worker (WEB_CONCURRENCY=1) or set REDIS_URL before scaling."
            )
        logger.warning(
            "Running in production WITHOUT Redis: the LLM spend cap, the rate limits, and the report cap are "
            "per-process, and the SSE event bus is in-process. You MUST run exactly ONE worker and ONE instance "
            "(no gunicorn --workers > 1, no horizontal autoscaling). Set REDIS_URL before scaling past one process."
        )
    logger.info("Agorem API ready (env=%s)", settings.environment)
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    init_sentry()  # before the app is built, so request handling is instrumented; a no-op without SENTRY_DSN
    app = FastAPI(title="Agorem API", version="0.1.0", lifespan=lifespan)

    # Rate limiting (slowapi).
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

    # Middleware: security headers + CORS locked to the frontend origin (credentials, no wildcard).
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    @app.api_route("/api/health", methods=["GET", "HEAD"], response_model=HealthResponse, tags=["health"])
    async def health() -> HealthResponse:
        """Liveness (does not touch the database). Also answers HEAD so a HEAD-only uptime pinger can keep a free host instance awake."""
        return HealthResponse(status="ok")

    @app.get("/api/ready", response_model=HealthResponse, tags=["health"])
    async def ready() -> HealthResponse:
        """Readiness — touches the database (SELECT 1)."""
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return HealthResponse(status="ready")

    # Feature routers (registered as features are built).
    app.include_router(pages_router)
    app.include_router(auth_router)
    app.include_router(account_router)
    app.include_router(credits_router)
    app.include_router(products_router)
    app.include_router(feedback_router)
    app.include_router(diagnostic_router)
    app.include_router(info_router)
    app.include_router(matching_router)
    app.include_router(agreements_router)
    app.include_router(agreements_account_router)
    app.include_router(ai_agreements_router)
    app.include_router(knowledge_assistant_router)
    app.include_router(invoices_to_spreadsheet_router)
    app.include_router(admin_router)

    return app


app = create_app()
