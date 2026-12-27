"""Auth primitives: JWT session tokens, the purpose-bound room pass, and bcrypt secret hashing.

Pure functions, asserted exactly. A forged or expired token, or a token of the wrong purpose, must decode
to None (never trusted); a malformed hash must compare False, never raise.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
from starlette.requests import Request

from app.config import get_settings
from app.core import security
from app.core.security import (
    create_room_pass,
    create_session_token,
    decode_room_pass,
    decode_session_token,
    hash_secret,
    verify_secret,
)


def _request_with_auth(auth: str | None) -> Request:
    """A minimal Starlette request carrying (or lacking) an Authorization header."""
    headers = [] if auth is None else [(b"authorization", auth.encode())]
    return Request({"type": "http", "headers": headers})


class TestSessionToken:
    def test_roundtrip_carries_identity(self):
        uid = uuid.uuid4()
        payload = decode_session_token(create_session_token(uid, "a@example.com"))
        assert payload is not None
        assert payload["sub"] == str(uid) and payload["email"] == "a@example.com"

    def test_garbage_is_rejected(self):
        assert decode_session_token("not.a.jwt") is None
        assert decode_session_token("") is None

    def test_wrong_signing_secret_is_rejected(self):
        forged = jwt.encode(
            {"sub": str(uuid.uuid4()), "exp": int((datetime.now(tz=timezone.utc) + timedelta(days=1)).timestamp())},
            "a-different-secret-of-sufficient-length-32+",
            algorithm="HS256",
        )
        assert decode_session_token(forged) is None

    def test_expired_token_is_rejected(self):
        secret = get_settings().jwt_secret
        expired = jwt.encode(
            {
                "sub": str(uuid.uuid4()),
                "email": "a@example.com",
                "exp": int((datetime.now(tz=timezone.utc) - timedelta(seconds=1)).timestamp()),
            },
            secret,
            algorithm="HS256",
        )
        assert decode_session_token(expired) is None


class TestRoomPass:
    def test_roundtrip_is_purpose_bound(self):
        aid = uuid.uuid4()
        payload = decode_room_pass(create_room_pass(aid, 3, ttl_hours=2))
        assert payload is not None
        assert payload["aid"] == str(aid) and payload["pv"] == 3

    def test_a_session_token_is_not_a_room_pass(self):
        # a validly-signed token of the wrong purpose must not pass the room-pass gate
        assert decode_room_pass(create_session_token(uuid.uuid4(), "a@example.com")) is None

    def test_garbage_is_rejected(self):
        assert decode_room_pass("nope") is None


class TestBearerTokenExtraction:
    """bearer_token_from_request pulls the JWT from `Authorization: Bearer <token>` (the session is a
    header token, not a cookie); anything else yields None so the caller stays unauthenticated."""

    def test_valid_bearer_returns_the_token(self):
        assert security.bearer_token_from_request(_request_with_auth("Bearer abc.def.ghi")) == "abc.def.ghi"

    def test_scheme_is_case_insensitive(self):
        assert security.bearer_token_from_request(_request_with_auth("bearer abc.def.ghi")) == "abc.def.ghi"

    def test_missing_header_is_none(self):
        assert security.bearer_token_from_request(_request_with_auth(None)) is None

    def test_non_bearer_scheme_is_none(self):
        assert security.bearer_token_from_request(_request_with_auth("Basic dXNlcjpwYXNz")) is None

    def test_empty_token_is_none(self):
        assert security.bearer_token_from_request(_request_with_auth("Bearer   ")) is None
        assert security.bearer_token_from_request(_request_with_auth("Bearer")) is None


class TestSecretHashing:
    def test_hash_then_verify(self):
        hashed = hash_secret("123456")
        assert verify_secret("123456", hashed) is True
        assert verify_secret("000000", hashed) is False

    def test_malformed_hash_compares_false_not_raises(self):
        assert verify_secret("123456", "not-a-bcrypt-hash") is False

    def test_each_hash_uses_a_distinct_salt(self):
        assert hash_secret("same-secret") != hash_secret("same-secret")
