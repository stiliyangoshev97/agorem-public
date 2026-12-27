"""app_settings — a small key/value (JSONB) store for operator-flippable config.

Foundational (seeded in the base migration); read by `pages`, `credits`, `security`, written by `admin`.
Keys: credit_eur_rate (int), credit_packs (array),
      llm_daily_budget_cents (int), llm_kill_switch (bool).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
