"""Enforced maintenance mode: a 503 gate on the spend/write endpoints, operator-exempt.

The maintenance flag is operator-managed at runtime in `app_settings` (`site_maintenance.active`), NOT an
env var, so it flips with no deploy or restart. To keep the per-request cost negligible the flag is read
through a short-TTL process cache (the `core/llm_budget` pattern); a toggle propagates within the TTL, and
the operator's own write resets the cache for an immediate effect in that process. The read fails OPEN (a
DB blip must never lock the whole app by accident). `require_app_available` is added only to the
client-facing spend/write routes; auth, the Stripe webhook, reads, and `/api/admin/*` are never gated.
"""

from __future__ import annotations

import logging
import time

from fastapi import Depends
from sqlalchemy import select

from app.config import get_settings
from app.core.dependencies import AuthIdentity, get_optional_identity, is_operator_email
from app.core.exceptions import AppException

logger = logging.getLogger(__name__)

_MAINTENANCE_KEY = "site_maintenance"
_TTL_SECONDS = 15.0
_cache: tuple[float, bool] | None = None  # (fetched_monotonic, active)


class MaintenanceException(AppException):
    status_code = 503
    code = "service_under_maintenance"


async def _load_active_from_db() -> bool:
    """Read `site_maintenance.active` from app_settings; fail OPEN (False) on any error."""
    try:
        from app.db.models.app_settings import AppSetting
        from app.db.session import async_session_factory

        async with async_session_factory() as session:
            value = await session.scalar(
                select(AppSetting.value).where(AppSetting.key == _MAINTENANCE_KEY)
            )
        return bool(value.get("active")) if isinstance(value, dict) else False
    except Exception as exc:  # noqa: BLE001 — a settings read must never lock the app
        logger.warning("maintenance: app_settings read failed, treating as not-in-maintenance: %s", exc)
        return False


async def is_maintenance_active() -> bool:
    """Whether site maintenance is on, via a short-TTL process cache over the app_settings read."""
    global _cache
    now = time.monotonic()
    if _cache is not None and now - _cache[0] < _TTL_SECONDS:
        return _cache[1]
    active = await _load_active_from_db()
    _cache = (now, active)
    return active


def reset_maintenance_cache() -> None:
    """Drop the cache so the next read hits the DB (called right after an operator toggles maintenance)."""
    global _cache
    _cache = None


async def require_app_available(
    identity: AuthIdentity | None = Depends(get_optional_identity),
) -> None:
    """503 for a non-operator while maintenance is on; the operator passes (so he can verify a fix).

    Declared AFTER `get_current_user` on a route, so an unauthenticated caller still gets 401 first.
    """
    if not await is_maintenance_active():
        return
    if identity is not None and is_operator_email(identity.email):
        return
    raise MaintenanceException("The service is under maintenance. Please try again shortly.")
