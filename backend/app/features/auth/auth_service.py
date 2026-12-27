"""Auth business logic: issue + verify the passwordless account-login code. No HTTP, no commit.

The code is a 6-digit secret (bcrypt-hashed at rest), looked up by email. Request endpoints do
constant-ish work and never reveal whether an account exists; account existence is revealed (as
`needs_name`) only after a valid code, i.e. only to someone who can read the inbox.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

from app.config import get_settings
from app.core.email_domains import is_disposable_email
from app.core.exceptions import ValidationException
from app.core.security import hash_secret, verify_secret
from app.db.models.auth_token import LOGIN
from app.db.models.user import User
from app.features.auth import auth_emails
from app.features.auth.auth_repository import AuthRepository

logger = logging.getLogger(__name__)

_TIMING_FLOOR_SECONDS = 0.20
# verify_login_code does more work on the existing-account path (_login writes) than on the needs_name
# path (early return). A higher floor pads EVERY verify outcome to the same wall-clock, so timing can't
# distinguish new-vs-existing even to a holder of a valid code (the slowest real path is well under this).
_LOGIN_VERIFY_FLOOR_SECONDS = 0.50
# Precomputed once: a throwaway hash so the "no active token" branch still pays the bcrypt cost (no timing oracle).
_DUMMY_HASH = hash_secret("timing-equaliser")


class InvalidCredentials(ValueError):
    """A login code that is wrong, expired, consumed, or over its attempt cap (generic on the wire)."""


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _normalise_email(raw: str) -> str:
    return raw.strip().lower()


class AuthService:
    def __init__(self, repository: AuthRepository) -> None:
        self._repo = repository
        self._settings = get_settings()

    async def _floor(self, started: float, *, floor: float = _TIMING_FLOOR_SECONDS) -> None:
        """Pad to a constant floor so request timing can't reveal account existence (or new-vs-existing)."""
        elapsed = time.monotonic() - started
        if elapsed < floor:
            await asyncio.sleep(floor - elapsed)

    # ── account login (email code) ──
    async def request_login_code(self, *, email: str) -> None:
        started = time.monotonic()
        email = _normalise_email(email)
        # Identity-first cost gate (0.70.0): refuse known throwaway inboxes before sending a code. This is a
        # domain policy, not account enumeration (it reveals nothing about whether an account exists).
        if is_disposable_email(email):
            raise ValidationException(
                "Please use a permanent email address, not a disposable one.", code="disposable_email"
            )
        # No user row is created here; it materialises only at verify (proven email ownership).
        await self._repo.expire_active_tokens(email=email, kind=LOGIN)
        code = f"{secrets.randbelow(1_000_000):06d}"
        await self._repo.create_token(
            email=email,
            kind=LOGIN,
            secret_hash=hash_secret(code),
            expires_at=_now() + timedelta(minutes=self._settings.otp_ttl_minutes),
        )
        await auth_emails.send_login_code_email(to=email, code=code)
        await self._floor(started)

    async def verify_login_code(
        self,
        *,
        email: str,
        code: str,
        name: str | None,
        terms_accepted: bool = False,
        marketing_opt_in: bool = False,
    ) -> tuple[User | None, bool]:
        """Verify a login code. Returns `(user, needs_consent)`.

        - existing account     → consume the code, log in, return `(user, False)`.
        - new email, no consent → return `(None, True)` WITHOUT consuming (the code stays valid for the
          follow-up); account existence is thus revealed only after a valid code (no enumeration). The
          follow-up step takes the required consent; the NAME is optional and can be set later (0.70.0).
        - new email + consent   → consume the code, create the account (name optional), log in, return
          `(user, False)`.
        A wrong/expired/over-attempted code raises `InvalidCredentials` (generic 422).
        """
        started = time.monotonic()
        try:
            email = _normalise_email(email)
            token = await self._repo.get_active_login(email=email)
            if token is None:
                verify_secret(code, _DUMMY_HASH)  # constant work — don't leak "a code is outstanding"
                raise InvalidCredentials()
            if not verify_secret(code, token.secret_hash):
                await self._repo.register_failed_attempt(token, max_attempts=self._settings.otp_max_attempts)
                raise InvalidCredentials()

            existing = await self._repo.get_user_by_email(email)
            if existing is None and not terms_accepted:
                # Valid code, but a brand-new account needs CONSENT (the Terms + Privacy). Do NOT consume:
                # the visitor resubmits the same still-valid code with consent (and an optional name). This
                # is the only post-verification fork; the name is no longer required here (set it later).
                return None, True

            await self._repo.mark_consumed(token)
            user = await self._login(
                email=email,
                name=name,
                existing=existing,
                terms_version=(self._settings.terms_version if existing is None else None),
                marketing_opt_in=(marketing_opt_in if existing is None else False),
            )
            return user, False
        finally:
            # Higher floor than the request endpoints: pads new-vs-existing to the same wall-clock too.
            await self._floor(started, floor=_LOGIN_VERIFY_FLOOR_SECONDS)

    async def _login(
        self,
        *,
        email: str,
        name: str | None,
        existing: User | None,
        terms_version: str | None = None,
        marketing_opt_in: bool = False,
    ) -> User:
        """Materialise/return the account for a proven email, sync the operator flag, stamp the login, and
        claim any prior anonymous diagnostics. Shared by `verify_login_code` and the diagnostic verify.
        Consent + marketing are forwarded to get_or_create_user, which applies them only on a fresh insert."""
        if existing is not None:
            user, is_new = existing, False
        else:
            user, is_new = await self._repo.get_or_create_user(
                email=email,
                name=(name.strip() if name else None),
                terms_version=terms_version,
                marketing_opt_in=marketing_opt_in,
            )
        # Keep the operator flag in sync with the allowlist on every verified login (the allowlist,
        # re-read per request by the operator guard, stays the authority; this is a cached convenience).
        user.is_operator = user.email.strip().lower() in self._settings.admin_email_list
        await self._repo.mark_logged_in(user)
        # The email is proven: claim any prior anonymous diagnostics so they show in the account.
        await self._repo.attach_anonymous_diagnostics(email=user.email, user_id=user.id)
        # Grant the one-time free taste (idempotent, guarded). Best-effort: never block login on it.
        granted = await self._grant_free_taste(user.id)
        # Welcome a brand-new account once: account ready, its free credits, and the free diagnostic.
        if is_new:
            await self._send_welcome(user, granted)
        return user

    async def _grant_free_taste(self, user_id: uuid.UUID) -> int:
        """Give a new account the one-time free taste so it can try one product. Idempotent + best-effort.

        Returns the credits granted on this call (0 if already granted) for the welcome email. Lazy import
        keeps auth's module load independent of the credits feature (there is no cycle: credits never
        imports auth). Granting credits is the credits feature's own guarded ledger logic, so we compose
        its service rather than duplicate it here."""
        try:
            from app.features.credits.credits_repository import CreditsRepository
            from app.features.credits.credits_service import CreditsService

            return await CreditsService(CreditsRepository(self._repo.session)).ensure_free_pass(user_id)
        except Exception:  # noqa: BLE001 — a free-taste hiccup must never block a login
            logger.warning("Free taste grant for %s failed; continuing login.", user_id, exc_info=True)
            return 0

    async def _send_welcome(self, user: User, free_credits: int) -> None:
        """Best-effort welcome email on first account creation; a mail hiccup must never block a login."""
        try:
            await auth_emails.send_welcome_email(
                to=user.email,
                name=user.name,
                free_credits=free_credits,
                diagnostic_url=f"{self._settings.frontend_origin}/diagnostic",
            )
        except Exception:  # noqa: BLE001
            logger.warning("Welcome email for %s failed; continuing login.", user.id, exc_info=True)
