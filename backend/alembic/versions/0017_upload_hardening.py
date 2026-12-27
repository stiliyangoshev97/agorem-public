"""upload hardening: per-owner daily upload cap + abandoned-upload retention window

Revision ID: 0017_upload_hardening
Revises: 0016_ai_agreements
Create Date: 2026-06-07

No schema change. Idempotently seeds two operator-tunable app_settings for the AI Agreements upload
action (which is free, so it is not bounded by credits): a generous per-owner daily upload cap and the
window after which an abandoned, never-evaluated upload is purged by the boot sweep. Both have code-side
int() fallbacks in the service, so the caps hold even before this seed runs. See SPEC Feature: AI
Agreements §3, §4, §8.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_upload_hardening"
down_revision: str | None = "0016_ai_agreements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Operator-set defaults (idempotently seeded; the operator tunes them later in app_settings).
_SETTINGS: dict[str, str] = {
    "aiagreements_upload_daily_max": "40",       # generous: a real owner never meets it
    "aiagreements_upload_retention_days": "7",   # purge an abandoned, never-evaluated upload after this
}


def upgrade() -> None:
    for key, raw in _SETTINGS.items():
        op.execute(
            sa.text(
                "INSERT INTO app_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
                "ON CONFLICT (key) DO NOTHING"
            ).bindparams(k=key, v=raw)
        )


def downgrade() -> None:
    for key in _SETTINGS:
        op.execute(sa.text("DELETE FROM app_settings WHERE key = :k").bindparams(k=key))
