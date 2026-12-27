"""Passwordless email-code auth, endpoint-level over the real app (httpx + ASGITransport).

The login code is captured (not emailed) via the `capture_login_code` fixture. Asserts the trust contract:
the request step never reveals whether an account exists (no enumeration, no user row), a brand-new email
needs consent before an account is created, the code is single-use, attempt-capped, and time-limited, an
existing account logs straight in, a bearer token gates `/account/me`, and the operator allowlist gates
`/admin`.
"""

from __future__ import annotations

from sqlalchemy import select

from app.config import get_settings
from app.db.models.user import User
from app.db.session import async_session_factory
from tests.auth_helpers import expire_login_token


async def _request_code(client, email: str, capture) -> str:
    response = await client.post("/api/auth/login/request", json={"email": email})
    assert response.status_code == 204, response.text
    return capture["code"]


def _authorize(client, verify_response) -> None:
    """Mirror the SPA: store the bearer token from a successful verify onto the client."""
    token = verify_response.json().get("token")
    if token:
        client.headers["Authorization"] = f"Bearer {token}"


def _deauthorize(client) -> None:
    """Mirror sign-out: the SPA discards the stored token (there is no server logout endpoint)."""
    client.headers.pop("Authorization", None)


class TestLoginRequest:
    async def test_request_returns_204_and_captures_a_six_digit_code(self, client, capture_login_code):
        response = await client.post("/api/auth/login/request", json={"email": "new@example.com"})
        assert response.status_code == 204
        assert len(capture_login_code["code"]) == 6 and capture_login_code["code"].isdigit()

    async def test_request_creates_no_user_row(self, client, capture_login_code):
        await client.post("/api/auth/login/request", json={"email": "ghost@example.com"})
        async with async_session_factory() as session:
            assert await session.scalar(select(User).where(User.email == "ghost@example.com")) is None

    async def test_request_for_any_email_is_204_no_enumeration(self, client, capture_login_code):
        # the same 204 whether or not an account exists, and a code is generated EITHER way (not gated on
        # account existence) so the request reveals nothing through behaviour, not only the status code
        assert (await client.post("/api/auth/login/request", json={"email": "anyone@example.com"})).status_code == 204
        assert len(capture_login_code.get("code", "")) == 6

    async def test_disposable_email_is_refused(self, client, capture_login_code):
        response = await client.post("/api/auth/login/request", json={"email": "x@mailinator.com"})
        assert response.status_code == 422 and "disposable_email" in response.text


class TestVerify:
    async def test_new_email_without_consent_needs_name_no_token_code_unconsumed(self, client, capture_login_code):
        code = await _request_code(client, "marco@example.com", capture_login_code)
        first = await client.post("/api/auth/login/verify", json={"email": "marco@example.com", "code": code})
        assert first.status_code == 200 and first.json()["needs_name"] is True
        assert first.json().get("token") is None  # no session issued yet
        # the code was NOT consumed: the same code with consent now completes registration
        second = await client.post(
            "/api/auth/login/verify",
            json={"email": "marco@example.com", "code": code, "name": "Marco", "terms_accepted": True},
        )
        assert second.status_code == 200 and second.json()["needs_name"] is False
        assert second.json()["user"]["email"] == "marco@example.com"
        token = second.json()["token"]
        assert isinstance(token, str) and token.count(".") == 2  # a JWT is returned in the body
        _authorize(client, second)
        assert (await client.get("/api/account/me")).status_code == 200  # the token authenticates

    async def test_consent_creates_account_records_name_and_marketing(self, client, capture_login_code):
        code = await _request_code(client, "consent@example.com", capture_login_code)
        response = await client.post(
            "/api/auth/login/verify",
            json={
                "email": "consent@example.com",
                "code": code,
                "name": "Consent User",
                "terms_accepted": True,
                "marketing_opt_in": True,
            },
        )
        assert response.status_code == 200
        user = response.json()["user"]
        assert user["name"] == "Consent User" and user["marketing_opt_in"] is True
        _authorize(client, response)
        assert (await client.get("/api/account/me")).status_code == 200  # the token authenticates

    async def test_code_is_single_use(self, client, capture_login_code):
        code = await _request_code(client, "once@example.com", capture_login_code)
        await client.post("/api/auth/login/verify", json={"email": "once@example.com", "code": code, "terms_accepted": True})
        replay = await client.post(
            "/api/auth/login/verify", json={"email": "once@example.com", "code": code, "terms_accepted": True}
        )
        assert replay.status_code == 422  # consumed on the first successful verify

    async def test_wrong_code_is_422(self, client, capture_login_code):
        await _request_code(client, "wrong@example.com", capture_login_code)
        assert (
            await client.post("/api/auth/login/verify", json={"email": "wrong@example.com", "code": "000000"})
        ).status_code == 422

    async def test_no_outstanding_code_is_422(self, client):
        assert (
            await client.post("/api/auth/login/verify", json={"email": "nocode@example.com", "code": "123456"})
        ).status_code == 422

    async def test_expired_code_is_422(self, client, capture_login_code):
        code = await _request_code(client, "expired@example.com", capture_login_code)
        await expire_login_token("expired@example.com")
        response = await client.post(
            "/api/auth/login/verify", json={"email": "expired@example.com", "code": code, "terms_accepted": True}
        )
        assert response.status_code == 422

    async def test_attempt_cap_burns_the_code(self, client, capture_login_code):
        code = await _request_code(client, "brute@example.com", capture_login_code)
        for _ in range(get_settings().otp_max_attempts):
            wrong = await client.post("/api/auth/login/verify", json={"email": "brute@example.com", "code": "000000"})
            assert wrong.status_code == 422
        # the now-burned token rejects even the CORRECT code
        right = await client.post(
            "/api/auth/login/verify", json={"email": "brute@example.com", "code": code, "terms_accepted": True}
        )
        assert right.status_code == 422

    async def test_existing_account_logs_in_without_name_or_consent(self, client, capture_login_code):
        code = await _request_code(client, "returning@example.com", capture_login_code)
        await client.post("/api/auth/login/verify", json={"email": "returning@example.com", "code": code, "terms_accepted": True})
        _deauthorize(client)  # sign out (client-side)
        code2 = await _request_code(client, "returning@example.com", capture_login_code)
        response = await client.post("/api/auth/login/verify", json={"email": "returning@example.com", "code": code2})
        assert response.status_code == 200 and response.json()["needs_name"] is False
        assert response.json()["token"]  # a fresh session token is issued

    async def test_consent_without_a_name_creates_a_nameless_account(self, client, capture_login_code):
        # the gate is CONSENT, not the name (the name is optional and can be set later, 0.70.0)
        code = await _request_code(client, "nameless@example.com", capture_login_code)
        response = await client.post(
            "/api/auth/login/verify", json={"email": "nameless@example.com", "code": code, "terms_accepted": True}
        )
        assert response.status_code == 200 and response.json()["needs_name"] is False
        assert response.json()["user"]["name"] in (None, "")
        assert response.json()["token"]  # the session token is issued

    async def test_re_requesting_after_a_burn_issues_a_fresh_code(self, client, capture_login_code):
        code1 = await _request_code(client, "fresh@example.com", capture_login_code)
        for _ in range(get_settings().otp_max_attempts):
            await client.post("/api/auth/login/verify", json={"email": "fresh@example.com", "code": "000000"})
        # code1 is burned; a NEW request issues a fresh code that does not inherit the burnt attempt state
        code2 = await _request_code(client, "fresh@example.com", capture_login_code)
        response = await client.post(
            "/api/auth/login/verify", json={"email": "fresh@example.com", "code": code2, "terms_accepted": True}
        )
        assert response.status_code == 200 and response.json()["needs_name"] is False  # latest-valid-wins


class TestSessionAndOperator:
    async def test_me_requires_authentication(self, client):
        assert (await client.get("/api/account/me")).status_code == 401

    async def test_logout_is_client_side_discarding_the_token(self, client, capture_login_code):
        code = await _request_code(client, "logout@example.com", capture_login_code)
        res = await client.post(
            "/api/auth/login/verify", json={"email": "logout@example.com", "code": code, "terms_accepted": True}
        )
        _authorize(client, res)
        assert (await client.get("/api/account/me")).status_code == 200
        # there is no server logout endpoint (stateless JWT); the SPA discards the token, and /me is 401 again
        assert (await client.post("/api/auth/logout")).status_code == 404
        _deauthorize(client)
        assert (await client.get("/api/account/me")).status_code == 401

    async def test_non_operator_is_forbidden_from_admin(self, client, capture_login_code):
        code = await _request_code(client, "regular@example.com", capture_login_code)
        res = await client.post(
            "/api/auth/login/verify", json={"email": "regular@example.com", "code": code, "terms_accepted": True}
        )
        _authorize(client, res)
        assert (await client.get("/api/admin/whoami")).status_code == 403

    async def test_operator_allowlist_grants_admin(self, client, capture_login_code, monkeypatch):
        monkeypatch.setattr(get_settings(), "admin_emails", "boss@example.com")
        code = await _request_code(client, "boss@example.com", capture_login_code)
        res = await client.post(
            "/api/auth/login/verify", json={"email": "boss@example.com", "code": code, "terms_accepted": True}
        )
        _authorize(client, res)
        assert (await client.get("/api/admin/whoami")).status_code == 200

    async def test_new_account_gets_the_one_time_free_taste(self, client, capture_login_code):
        code = await _request_code(client, "taste@example.com", capture_login_code)
        res = await client.post(
            "/api/auth/login/verify", json={"email": "taste@example.com", "code": code, "terms_accepted": True}
        )
        _authorize(client, res)
        balance = (await client.get("/api/account/me")).json()["wallet"]["credits_balance"]
        assert balance > 0  # the one-time free taste landed in the purchased bucket
        # re-login must not grant it again (the grant is idempotent)
        _deauthorize(client)
        code2 = await _request_code(client, "taste@example.com", capture_login_code)
        res2 = await client.post("/api/auth/login/verify", json={"email": "taste@example.com", "code": code2})
        _authorize(client, res2)
        assert (await client.get("/api/account/me")).json()["wallet"]["credits_balance"] == balance

    async def test_account_deletion_revokes_access_and_frees_the_email(self, client, capture_login_code):
        code = await _request_code(client, "erase@example.com", capture_login_code)
        res = await client.post(
            "/api/auth/login/verify", json={"email": "erase@example.com", "code": code, "terms_accepted": True}
        )
        _authorize(client, res)
        assert (await client.get("/api/account/me")).status_code == 200
        assert (await client.delete("/api/account/me")).status_code == 204  # right to erasure
        # erasure tombstones the row AND sets is_active=False, so the SAME token is revoked on any
        # active-gated route (is_active is re-read per request, the operator-deactivation revocation model).
        assert (await client.get("/api/account/products")).status_code == 403
        async with async_session_factory() as session:
            assert await session.scalar(select(User).where(User.email == "erase@example.com")) is None  # tombstoned
        _deauthorize(client)  # the SPA discards the token on deletion; the user is fully signed out
        code2 = await _request_code(client, "erase@example.com", capture_login_code)
        again = await client.post(
            "/api/auth/login/verify", json={"email": "erase@example.com", "code": code2, "terms_accepted": True}
        )
        assert again.status_code == 200  # the freed email registers a fresh account
