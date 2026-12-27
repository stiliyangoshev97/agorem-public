"""agreements signing redesign: place a real signature on the document (Scan -> Sign)

Revision ID: 0021_agreements_signing
Revises: 0020_drop_info_corpus
Create Date: 2026-06-07

The AI Agreements product becomes two plain steps: Scan (the paid contract reading, unchanged) then
Sign (place a real signature ON the document, free), then download or email. This migration adds the
storage the placed signature needs and the trace link from a signed agreement to the scan it came from,
and tightens the evaluation source to PDF-only (paste is removed). See SPEC Feature: AI Agreements §7.

- agreement_signatures.placements (jsonb) + signature_png (bytea): the placed-signature geometry +
  image, FROZEN write-once (enforced in code). Null for legacy/operator typed-name HTML rows.
- agreements.evaluation_id: the contract_evaluations row a signed PDF came from (trace), ON DELETE SET NULL.
- contract_evaluations.filename: original upload filename for the readings/documents lists.
- contract_evaluations.source CHECK tightened ('upload','paste') -> ('upload'). Paste is a removed,
  un-signable path with no production rows; any dev-only 'paste' readings (no PDF, no signed agreement,
  no downstream FK) are deleted first so the tightened constraint applies cleanly.

downgrade() reverses the schema and relaxes the source CHECK back; deleted 'paste' rows are not restored
(they were dead, un-signable readings). Migration 0006 (pgvector) is untouched and still replays.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021_agreements_signing"
down_revision: str | None = "0020_drop_info_corpus"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Operator-set defaults (idempotently seeded; the operator tunes them later in app_settings).
_SETTINGS: dict[str, str] = {
    "aiagreements_signature_png_max_bytes": "262144",  # 256 KiB cap on the placed signature image
    "aiagreements_placements_max": "10",               # max placements per signature
    "aiagreements_placement_min": "0.01",              # min placement width/height (fraction of the page)
    "aiagreements_send_recipients_max": "10",          # max recipients per send (delivery, not signing)
}


def upgrade() -> None:
    # ── the placed-signature storage (frozen write-once in code) ──
    op.add_column("agreement_signatures", sa.Column("placements", postgresql.JSONB(), nullable=True))
    op.add_column("agreement_signatures", sa.Column("signature_png", sa.LargeBinary(), nullable=True))

    # ── trace a signed document back to the scan it came from ──
    op.add_column(
        "agreements",
        sa.Column(
            "evaluation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("contract_evaluations.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    # ── contract_evaluations: PDF-only (paste removed) + a filename for the lists ──
    op.add_column("contract_evaluations", sa.Column("filename", sa.Text(), nullable=True))
    # Paste is a removed, un-signable path (no PDF bytes, no signed agreement, no downstream FK). Remove
    # any dev-only 'paste' readings so the tightened CHECK applies cleanly (no production 'paste' rows).
    op.execute("DELETE FROM contract_evaluations WHERE source = 'paste'")
    op.drop_constraint("contract_evaluations_source_valid", "contract_evaluations", type_="check")
    op.create_check_constraint(
        "contract_evaluations_source_valid", "contract_evaluations", "source in ('upload')"
    )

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

    op.drop_constraint("contract_evaluations_source_valid", "contract_evaluations", type_="check")
    op.create_check_constraint(
        "contract_evaluations_source_valid", "contract_evaluations", "source in ('upload', 'paste')"
    )
    op.drop_column("contract_evaluations", "filename")

    op.drop_column("agreements", "evaluation_id")

    op.drop_column("agreement_signatures", "signature_png")
    op.drop_column("agreement_signatures", "placements")
