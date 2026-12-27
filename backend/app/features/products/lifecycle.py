"""Product lifecycle gating: the single source of truth for who may see and run a product.

The control axis is IDENTITY (operator / beta tester / everyone), never the environment. These are pure
functions over a Product row + the caller's verified email, shared by the generic run path
(products_service) and every product with its own run path (AI Agreements' scan), so the gate is
identical everywhere. Statuses: draft (invisible to non-operators) / coming_soon (visible, non-runnable)
/ beta (runnable only by beta_emails) / live (runnable by all) / maintenance (visible, non-runnable, with
the operator's client-visible reason).
"""

from __future__ import annotations

from app.config import get_settings
from app.db.models.product import Product

# Codes returned to the client when a run is refused for lifecycle reasons (both 409, no charge).
NOT_LIVE_CODE = "product_not_live"
MAINTENANCE_CODE = "product_maintenance"


def _norm(email: str | None) -> str:
    return (email or "").strip().lower()


def is_operator(email: str | None) -> bool:
    """True when the caller's email is on the ADMIN_EMAILS allowlist (re-read from config per call)."""
    e = _norm(email)
    return bool(e) and e in get_settings().admin_email_list


def is_visible(product: Product, *, email: str | None) -> bool:
    """The operator sees every product (including drafts); everyone else sees everything but drafts."""
    if is_operator(email):
        return True
    return product.status != "draft"


def is_runnable(product: Product, *, email: str | None) -> bool:
    """The operator can run any status; everyone else runs `live`, plus `beta` when allowlisted."""
    if is_operator(email):
        return True
    if product.status == "live":
        return True
    if product.status == "beta":
        return _norm(email) in {_norm(x) for x in (product.beta_emails or [])}
    return False


def conflict_code(product: Product) -> str:
    """The refusal code for a non-runnable product: maintenance is distinct so the client shows the reason."""
    return MAINTENANCE_CODE if product.status == "maintenance" else NOT_LIVE_CODE


def resolve_notice(product: Product) -> str | None:
    """The operator's per-product message for the product's current non-runnable state.

    Maintenance -> the maintenance message; otherwise (coming_soon / beta-as-non-tester) -> the coming-soon
    message. Returns None when the operator set no custom message (the frontend then falls back to its
    generic copy).
    """
    messages = product.lifecycle_messages or {}
    key = "maintenance" if product.status == "maintenance" else "coming_soon"
    slot = messages.get(key) or {}
    text = slot.get("en")
    if isinstance(text, str) and text.strip():
        return text
    return None
