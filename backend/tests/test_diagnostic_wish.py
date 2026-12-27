"""The diagnostic wish-box is a one-shot, owner-only write (SPEC: Diagnostic), endpoint-level over the
real app (httpx + ASGITransport). Asserts the hardening: auth is required, the session's owner is the only
one who can write, a wish is recorded once (a second attempt is refused, never overwritten), an empty wish
is rejected, and an unknown/non-owned session is a 404 (no enumeration)."""

from __future__ import annotations

import uuid

from app.db.models.diagnostic import STATUS_COMPLETED, DiagnosticSession
from app.db.session import async_session_factory
from tests.auth_helpers import authed_client, create_user, make_client


async def _create_session(user_id: uuid.UUID, *, wish: str | None = None) -> uuid.UUID:
    """A completed diagnostic owned by user_id (the wish endpoint gates on ownership, not status)."""
    async with async_session_factory() as session:
        row = DiagnosticSession(
            id=uuid.uuid4(), user_id=user_id, status=STATUS_COMPLETED, wish_box=wish
        )
        session.add(row)
        await session.commit()
        return row.id


async def _wish_box(session_id: uuid.UUID) -> str | None:
    async with async_session_factory() as session:
        row = await session.get(DiagnosticSession, session_id)
        return row.wish_box if row is not None else None


async def test_wish_without_auth_is_rejected() -> None:
    user_id, _ = await create_user()
    session_id = await _create_session(user_id)
    async with make_client() as client:
        response = await client.post(
            f"/api/diagnostic/{session_id}/wish", json={"wish": "faster invoices"}
        )
    assert response.status_code == 401, response.text
    assert await _wish_box(session_id) is None


async def test_owner_first_wish_is_stored() -> None:
    user_id, email = await create_user()
    session_id = await _create_session(user_id)
    async with authed_client(user_id, email) as client:
        response = await client.post(
            f"/api/diagnostic/{session_id}/wish", json={"wish": "a scheduling tool"}
        )
    assert response.status_code == 204, response.text
    assert await _wish_box(session_id) == "a scheduling tool"


async def test_second_wish_is_conflict_and_never_overwrites() -> None:
    user_id, email = await create_user()
    session_id = await _create_session(user_id, wish="a scheduling tool")
    async with authed_client(user_id, email) as client:
        response = await client.post(
            f"/api/diagnostic/{session_id}/wish", json={"wish": "something completely different"}
        )
    assert response.status_code == 409, response.text
    assert response.json()["error"] == "wish_already_submitted"
    assert await _wish_box(session_id) == "a scheduling tool"  # the first wish stands


async def test_non_owner_cannot_write_and_gets_404() -> None:
    owner_id, _ = await create_user()
    other_id, other_email = await create_user()
    session_id = await _create_session(owner_id)
    async with authed_client(other_id, other_email) as client:
        response = await client.post(
            f"/api/diagnostic/{session_id}/wish", json={"wish": "peeking at your diagnostic"}
        )
    assert response.status_code == 404, response.text  # no enumeration
    assert await _wish_box(session_id) is None  # untouched


async def test_empty_or_absent_wish_is_rejected() -> None:
    user_id, email = await create_user()
    session_id = await _create_session(user_id)
    async with authed_client(user_id, email) as client:
        whitespace = await client.post(f"/api/diagnostic/{session_id}/wish", json={"wish": "   "})
        absent = await client.post(f"/api/diagnostic/{session_id}/wish", json={})
    assert whitespace.status_code == 422, whitespace.text
    assert absent.status_code == 422, absent.text
    assert await _wish_box(session_id) is None


async def test_unknown_session_is_404() -> None:
    user_id, email = await create_user()
    async with authed_client(user_id, email) as client:
        response = await client.post(
            f"/api/diagnostic/{uuid.uuid4()}/wish", json={"wish": "hello"}
        )
    assert response.status_code == 404, response.text
