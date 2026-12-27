"""The diagnostic start is Turnstile-gated BEFORE any LLM call (SPEC: `POST /api/diagnostic
{ turnstile_token }`; CLAUDE.md: "Turnstile verified server-side before any LLM call").

Endpoint-level over the real app (httpx + ASGITransport). No Claude call and no asserted AI text: the
diagnostic controller is replaced by a spy via `app.dependency_overrides`, so every test can assert the
thing that actually matters, that a refused request never reaches the controller (and therefore never
seeds an interview or spends a token). Cloudflare's `siteverify` is replaced by a fake HTTP client, so
the suite never touches the network.

The production default in dev is a BYPASS (no `TURNSTILE_SECRET_KEY`), so each test that exercises the
gate installs a secret first; one test pins the bypass itself, and one pins production failing closed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select

from app.core import turnstile as turnstile_module
from app.db.models.diagnostic import DiagnosticSession
from app.db.session import async_session_factory
from app.features.diagnostic.diagnostic_dependencies import get_diagnostic_controller
from app.features.diagnostic.diagnostic_routes import _TURNSTILE_ACTION
from app.features.diagnostic.diagnostic_schemas import StartResponse
from app.main import app
from tests.auth_helpers import authed_client, create_user

VALID_TOKEN = "a-real-looking-turnstile-token"


class _ControllerSpy:
    """Stands in for DiagnosticController. Records whether start() was reached; never calls Claude."""

    def __init__(self) -> None:
        self.start_calls = 0

    async def start(self, data: Any, *, identity: Any) -> StartResponse:
        self.start_calls += 1
        return StartResponse(id=uuid.uuid4(), status="in_progress", question="What does the business do?")


@dataclass
class _FakeResponse:
    payload: dict[str, Any]

    def json(self) -> dict[str, Any]:
        return self.payload


class _FakeHttpClient:
    """Stands in for httpx.AsyncClient: records the siteverify payload, returns a canned body."""

    def __init__(self, payload: dict[str, Any], sink: dict[str, Any]) -> None:
        self._payload = payload
        self._sink = sink

    async def __aenter__(self) -> "_FakeHttpClient":
        return self

    async def __aexit__(self, *_exc: Any) -> None:
        return None

    async def post(self, url: str, data: dict[str, Any]) -> _FakeResponse:
        self._sink["url"] = url
        self._sink["data"] = data
        return _FakeResponse(self._payload)


class _FakeHttpxModule:
    """Swapped in for the `httpx` NAME bound inside core.turnstile, never for the httpx module itself:
    patching `httpx.AsyncClient` globally would also replace the test suite's own ASGI client."""

    HTTPError = httpx.HTTPError

    def __init__(self, payload: dict[str, Any], sink: dict[str, Any]) -> None:
        self._payload = payload
        self._sink = sink

    def AsyncClient(self, **_kwargs: Any) -> _FakeHttpClient:  # noqa: N802 (mirrors the httpx name)
        return _FakeHttpClient(self._payload, self._sink)


@pytest.fixture
def turnstile_env(monkeypatch: pytest.MonkeyPatch):
    """Install a Turnstile secret + a fake siteverify, and swap the controller for a spy."""
    spy = _ControllerSpy()
    app.dependency_overrides[get_diagnostic_controller] = lambda: spy
    sink: dict[str, Any] = {}

    def configure(*, secret: str | None, siteverify: dict[str, Any] | None, production: bool = False) -> None:
        settings = turnstile_module.get_settings()

        class _Settings:
            turnstile_secret_key = secret
            is_production = production

            def __getattr__(self, name: str) -> Any:  # anything else falls through to the real settings
                return getattr(settings, name)

        monkeypatch.setattr(turnstile_module, "get_settings", lambda: _Settings())
        if siteverify is not None:
            monkeypatch.setattr(turnstile_module, "httpx", _FakeHttpxModule(siteverify, sink))

    try:
        yield configure, spy, sink
    finally:
        app.dependency_overrides.pop(get_diagnostic_controller, None)


async def _sessions_count() -> int:
    async with async_session_factory() as session:
        return (await session.execute(select(func.count()).select_from(DiagnosticSession))).scalar_one()


async def _start(body: dict[str, Any] | None = None):
    user_id, email = await create_user()
    async with authed_client(user_id, email) as client:
        return await client.post("/api/diagnostic", json=body if body is not None else {})


# ── the gate refuses before the controller (and therefore before any LLM call) ──


async def test_missing_token_is_refused_before_the_controller(turnstile_env) -> None:
    configure, spy, _ = turnstile_env
    configure(secret="s3cret", siteverify=None)

    response = await _start({})

    assert response.status_code == 403, response.text
    assert spy.start_calls == 0, "the controller ran, so an LLM call was reachable without a bot check"
    assert await _sessions_count() == 0, "a diagnostic session was seeded despite the refusal"


async def test_null_token_is_refused_before_the_controller(turnstile_env) -> None:
    configure, spy, _ = turnstile_env
    configure(secret="s3cret", siteverify=None)

    response = await _start({"turnstile_token": None})

    assert response.status_code == 403, response.text
    assert spy.start_calls == 0
    assert await _sessions_count() == 0


async def test_failed_siteverify_is_refused_before_the_controller(turnstile_env) -> None:
    configure, spy, _ = turnstile_env
    configure(secret="s3cret", siteverify={"success": False, "error-codes": ["invalid-input-response"]})

    response = await _start({"turnstile_token": VALID_TOKEN})

    assert response.status_code == 403, response.text
    assert spy.start_calls == 0
    assert await _sessions_count() == 0


async def test_token_minted_for_another_action_is_refused(turnstile_env) -> None:
    """Action binding: a token minted on the login form cannot be replayed against the diagnostic."""
    configure, spy, _ = turnstile_env
    configure(secret="s3cret", siteverify={"success": True, "action": "login_request"})

    response = await _start({"turnstile_token": VALID_TOKEN})

    assert response.status_code == 403, response.text
    assert spy.start_calls == 0
    assert await _sessions_count() == 0


# ── the gate lets a real visitor through, and sends the right things to Cloudflare ──


async def test_valid_token_reaches_the_controller(turnstile_env) -> None:
    configure, spy, _ = turnstile_env
    configure(secret="s3cret", siteverify={"success": True, "action": _TURNSTILE_ACTION})

    response = await _start({"turnstile_token": VALID_TOKEN})

    assert response.status_code == 201, response.text
    assert spy.start_calls == 1


async def test_siteverify_is_called_with_the_secret_and_the_token(turnstile_env) -> None:
    configure, _, sink = turnstile_env
    configure(secret="s3cret", siteverify={"success": True, "action": _TURNSTILE_ACTION})

    await _start({"turnstile_token": VALID_TOKEN})

    assert sink["url"] == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    assert sink["data"]["secret"] == "s3cret"
    assert sink["data"]["response"] == VALID_TOKEN
    assert "remoteip" in sink["data"]


# ── the two configuration edges ──


async def test_dev_without_a_secret_bypasses_the_check(turnstile_env) -> None:
    """No TURNSTILE_SECRET_KEY in dev: the check bypasses so local work and the smokes still run."""
    configure, spy, _ = turnstile_env
    configure(secret=None, siteverify=None, production=False)

    response = await _start({})

    assert response.status_code == 201, response.text
    assert spy.start_calls == 1


async def test_production_without_a_secret_fails_closed(turnstile_env) -> None:
    """A misconfigured production must refuse, never silently drop the bot check."""
    configure, spy, _ = turnstile_env
    configure(secret=None, siteverify=None, production=True)

    response = await _start({"turnstile_token": VALID_TOKEN})

    assert response.status_code == 403, response.text
    assert spy.start_calls == 0
    assert await _sessions_count() == 0


# ── the action string is the contract between the two halves ──


def test_backend_action_matches_the_frontend_union() -> None:
    """`useTurnstile('diagnostic_start')` mints the token; a mismatch here would 403 every real visitor."""
    from pathlib import Path

    hook = Path(__file__).resolve().parents[2] / "frontend/src/shared/components/turnstile/useTurnstile.tsx"
    assert f"'{_TURNSTILE_ACTION}'" in hook.read_text(encoding="utf-8")
