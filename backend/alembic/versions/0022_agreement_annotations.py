"""agreement annotations: the signer's own free-text notes placed on the document at sign time

Revision ID: 0022_agreement_annotations
Revises: 0021_agreements_signing
Create Date: 2026-06-08

The Sign step gains OPTIONAL free-text notes the signer types (a date a contract does not pre-print, a
printed name, a reference) and drags onto the page exactly like the signature. The signature stays
required; notes are optional. The app auto-fills nothing. The notes are frozen write-once with the
signature and stamped onto the page as real text. See SPEC Feature: AI Agreements §7.

- agreement_signatures.annotations (jsonb): a list of {text, page, x, y, w, h} (the signer's own
  free-text notes + their normalised placement), FROZEN write-once (enforced in code). Null or [] when
  the signer added no notes; null for legacy/operator typed-name HTML rows.
- app_settings: aiagreements_annotations_max + aiagreements_annotation_text_max (operator-tunable). The
  minimum box size reuses the existing aiagreements_placement_min (no new setting).

downgrade() drops the column and the two seeded settings. Migration 0006 (pgvector) is untouched and
still replays.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022_agreement_annotations"
down_revision: str | None = "0021_agreements_signing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Operator-set defaults (idempotently seeded; the operator tunes them later in app_settings).
_SETTINGS: dict[str, str] = {
    "aiagreements_annotations_max": "12",       # max free-text notes per signature
    "aiagreements_annotation_text_max": "120",  # max characters per note
}


def upgrade() -> None:
    # ── the signer's own free-text notes + geometry (frozen write-once in code) ──
    op.add_column("agreement_signatures", sa.Column("annotations", postgresql.JSONB(), nullable=True))

    # ── idempotent app_settings seed (operator-set defaults) ──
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

    op.drop_column("agreement_signatures", "annotations")
