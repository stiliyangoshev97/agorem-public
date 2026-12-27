"""Minimal structured-ish logging setup, called once from the app lifespan."""

from __future__ import annotations

import logging

from app.config import get_settings


def setup_logging() -> None:
    """Configure root logging once. Verbose in dev, lean in prod."""
    settings = get_settings()
    level = logging.INFO if settings.is_production else logging.DEBUG
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(name)s — %(message)s",
        datefmt="%H:%M:%S",
    )
    # Quiet noisy third parties.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
