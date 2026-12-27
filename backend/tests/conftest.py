"""Pytest harness for the backend suite.

Runs against an isolated `agorem_test` database (NEVER the dev DB), the in-memory counters/budget path
(no REDIS_URL, the active single-process production path), and the app's real session boundary. See
SPEC: Cross-Cutting -> Testing & CI. The DATABASE_URL override must happen before any app import, because
`app/db/session.py` binds its engine at import time.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from pathlib import Path

# ── point at an isolated test DB BEFORE the app's engine binds (env var > .env in pydantic-settings) ──
_BACKEND_DIR = Path(__file__).resolve().parent.parent
_TEST_DB_URL = os.environ.get("TEST_DATABASE_URL") or "postgresql+asyncpg://localhost/agorem_test"
if "test" not in _TEST_DB_URL:  # refuse to run against a non-test DB (never truncate real data)
    raise RuntimeError(f"Refusing to run tests against a non-test database: {_TEST_DB_URL!r}")
os.environ["DATABASE_URL"] = _TEST_DB_URL
os.environ.pop("REDIS_URL", None)  # force the in-memory counters/budget path (the active prod path)

import asyncpg  # noqa: E402
import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from app.db.models.user import User  # noqa: E402
from app.db.session import async_session_factory, engine  # noqa: E402
from app.main import app  # noqa: E402
from tests.stripe_helpers import TEST_WEBHOOK_SECRET  # noqa: E402

# Tables truncated before each test. `users` CASCADE clears every user-owned table (wallets, subscriptions,
# the ledger, matches, runs, agreements + signatures, ...); `stripe_events` and `auth_tokens` have no user
# FK (auth_tokens is keyed by email) so they are listed explicitly. The seeded reference tables
# (app_settings, products, question seeds) are preserved.
_TRUNCATE = "TRUNCATE TABLE users, auth_tokens, stripe_events RESTART IDENTITY CASCADE"


async def _create_test_db_if_missing() -> None:
    url = make_url(_TEST_DB_URL)
    kwargs: dict = {"host": url.host or "localhost", "port": url.port or 5432, "database": "postgres"}
    if url.username:
        kwargs["user"] = url.username
    if url.password:
        kwargs["password"] = url.password
    conn = await asyncpg.connect(**kwargs)
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database)
        if not exists:
            await conn.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
def _setup_database():
    """Create the test DB if missing and build the schema with real migrations. Sync (asyncio.run + a
    subprocess) so it needs no session-scoped event loop."""
    asyncio.run(_create_test_db_if_missing())
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=_BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": _TEST_DB_URL},
        check=True,
    )
    yield


@pytest.fixture(autouse=True)
def _test_runtime():
    """Disable the rate limiter and pin a known Stripe webhook secret for deterministic signing."""
    limiter.enabled = False
    get_settings().stripe_webhook_secret = TEST_WEBHOOK_SECRET
    yield


@pytest_asyncio.fixture(autouse=True)
async def _clean_db():
    """Truncate mutable tables before each test, then dispose the engine pool after, so the next test's
    event loop opens fresh connections (asyncpg connections are bound to the loop that created them).

    `products` is a preserved seed table, so test-created products (slug `test-*`) are NOT cleared by the
    CASCADE; they are swept here after the truncate (which has already removed every `product_run` via the
    users CASCADE, so the delete never trips the run's RESTRICT FK). The real seeded catalogue is untouched.
    """
    async with engine.begin() as conn:
        await conn.execute(text(_TRUNCATE))
        await conn.execute(text("DELETE FROM products WHERE slug LIKE 'test-%'"))
    yield
    await engine.dispose()


@pytest_asyncio.fixture
async def client():
    """An httpx client bound to the app via ASGITransport (no network, no lifespan)."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def make_user():
    """Factory: insert a User and return its id."""

    async def _make(email: str | None = None, name: str = "Test User") -> uuid.UUID:
        async with async_session_factory() as session:
            user = User(
                id=uuid.uuid4(), name=name, email=email or f"u-{uuid.uuid4().hex[:10]}@example.com"
            )
            session.add(user)
            await session.commit()
            return user.id

    return _make


@pytest.fixture
def budget_env():
    """Install the cost-guard seams (in-memory counter + controllable budget/kill + in-memory ledger sink)
    for the duration of a test, then restore the originals. No DB, no Redis, no LLM is touched."""
    from tests.cost_helpers import BudgetEnv

    env = BudgetEnv().install()
    yield env
    env.restore()


@pytest.fixture
def register_handler():
    """Register a fake product handler into the HANDLERS registry for a test slug, then remove it. Lets the
    product-run engine execute deterministically with no LLM call."""
    from app.features.products.products_handlers import HANDLERS, ProductHandler
    from tests.products_helpers import SampleInput

    added: list[str] = []

    def _register(slug: str, run, *, input_model=None) -> None:
        HANDLERS[slug] = ProductHandler(input_model=input_model or SampleInput, run=run)
        added.append(slug)

    yield _register
    for slug in added:
        HANDLERS.pop(slug, None)


@pytest.fixture
def capture_login_code():
    """Monkeypatch the login-code email so the 6-digit code is captured (not sent) for the verify step."""
    from app.features.auth import auth_emails

    captured: dict[str, str] = {}
    original = auth_emails.send_login_code_email

    async def _capture(*, to: str, code: str) -> None:
        captured["email"] = to
        captured["code"] = code

    auth_emails.send_login_code_email = _capture  # type: ignore[assignment]
    yield captured
    auth_emails.send_login_code_email = original  # type: ignore[assignment]


@pytest.fixture
def agreements_env():
    """Offline agreements environment: a fake PDF backend + captured agreement emails (nothing rendered or
    sent). Returns {'fake': FakePdf, 'emails': [(kind, kwargs), ...]}. `fake.fail = True` simulates a render
    failure after the legal act."""
    from app.core import pdf as pdf_client
    from app.features.agreements import agreements_emails

    emails: list[tuple[str, dict]] = []

    class FakePdf:
        mode = "fake"
        fail = False

        def render(self, html: str) -> bytes:
            if self.fail:
                raise RuntimeError("pdf render boom")
            return b"%PDF-1.4 fake agreement"

    fake = FakePdf()
    pdf_client.set_pdf_backend(fake)
    originals = (
        agreements_emails.send_sign_link,
        agreements_emails.send_executed_copy,
        agreements_emails.send_operator_executed,
    )

    async def _cap_link(**kw) -> None:
        emails.append(("sign_link", kw))

    async def _cap_exec(**kw) -> None:
        emails.append(("executed", kw))

    async def _cap_op(**kw) -> None:
        emails.append(("operator", kw))

    agreements_emails.send_sign_link = _cap_link  # type: ignore[assignment]
    agreements_emails.send_executed_copy = _cap_exec  # type: ignore[assignment]
    agreements_emails.send_operator_executed = _cap_op  # type: ignore[assignment]
    yield {"fake": fake, "emails": emails}
    (
        agreements_emails.send_sign_link,
        agreements_emails.send_executed_copy,
        agreements_emails.send_operator_executed,
    ) = originals
    pdf_client.reset_pdf_client()


@pytest.fixture
def fake_claude():
    """Inject a deterministic offline Claude backend and restore the real one afterward. Returns a factory
    so a test sets the mode/usage/error/sleep it needs (default: a billed `api` backend, fixed completion)."""
    from app.core.claude_client import reset_claude_client, set_claude_backend
    from tests.cost_helpers import FakeClaudeBackend

    created: list[FakeClaudeBackend] = []

    def _make(**kwargs) -> FakeClaudeBackend:
        backend = FakeClaudeBackend(**kwargs)
        set_claude_backend(backend)
        created.append(backend)
        return backend

    yield _make
    reset_claude_client()
