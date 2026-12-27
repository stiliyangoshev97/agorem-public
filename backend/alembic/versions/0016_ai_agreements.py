"""ai_agreements: generalise the signing engine + contract_evaluations + seed the product

Revision ID: 0016_ai_agreements
Revises: 0015_matching
Create Date: 2026-06-07

The first self-serve product. Generalises the agreements engine IN PLACE (no fork): a canonical-PDF
signable artifact, up to two role-derived signatures, an owner self-issue path alongside the operator
path, and a partially_signed state. Adds the owner-scoped contract_evaluations table (the paid, grounded
contract-review result). Seeds the ai-agreements catalogue row (sort_order 0) and the operator-set price
+ upload caps. See SPEC Feature: AI Agreements §7.

downgrade() leaves agreements.document_html nullable on purpose: upload-sourced rows have no HTML, so
restoring NOT NULL would fail. Everything else is reversed.
"""
from __future__ import annotations

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_ai_agreements"
down_revision: str | None = "0015_matching"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Operator-set defaults (idempotently seeded; the operator tunes them later in app_settings).
_SETTINGS: dict[str, str] = {
    "aiagreements_evaluate_credits": "80",
    "aiagreements_admin_grant_max_credits": "100",
    "aiagreements_upload_max_bytes": "5242880",   # 5 MiB
    "aiagreements_upload_max_pages": "50",
    "aiagreements_doc_max_chars": "30000",
    "aiagreements_send_daily_max": "20",
}


def upgrade() -> None:
    # ── generalise agreements ──
    op.add_column(
        "agreements",
        sa.Column(
            "issuer_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "agreements",
        sa.Column("required_signers", sa.SmallInteger(), nullable=False, server_default=sa.text("1")),
    )
    op.add_column(
        "agreements",
        sa.Column("source", sa.Text(), nullable=False, server_default="html"),
    )
    op.add_column("agreements", sa.Column("source_pdf", sa.LargeBinary(), nullable=True))
    op.add_column("agreements", sa.Column("canonical_pdf_sha256", sa.Text(), nullable=True))
    op.alter_column("agreements", "document_html", existing_type=sa.Text(), nullable=True)

    op.create_check_constraint(
        "agreements_required_signers_valid", "agreements", "required_signers in (1, 2)"
    )
    op.create_check_constraint("agreements_source_valid", "agreements", "source in ('html', 'upload')")

    # Widen the status check to add 'partially_signed'.
    op.drop_constraint("agreements_status_valid", "agreements", type_="check")
    op.create_check_constraint(
        "agreements_status_valid",
        "agreements",
        "status in ('draft', 'sent', 'partially_signed', 'signed', 'void')",
    )
    op.create_index("ix_agreements_issuer_created", "agreements", ["issuer_user_id", "created_at"])

    # ── generalise agreement_signatures: 1:1 -> up to two role-derived rows ──
    op.drop_constraint("agreement_signatures_agreement_id_key", "agreement_signatures", type_="unique")
    op.add_column("agreement_signatures", sa.Column("signer_role", sa.Text(), nullable=True))
    op.execute("UPDATE agreement_signatures SET signer_role = 'counterparty' WHERE signer_role IS NULL")
    op.alter_column("agreement_signatures", "signer_role", existing_type=sa.Text(), nullable=False)
    op.create_check_constraint(
        "agreement_signatures_role_valid",
        "agreement_signatures",
        "signer_role in ('owner', 'counterparty')",
    )
    op.create_unique_constraint(
        "uq_agreement_signatures_role", "agreement_signatures", ["agreement_id", "signer_role"]
    )

    # ── contract_evaluations (owner-scoped paid evaluation result) ──
    op.create_table(
        "contract_evaluations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_pdf", sa.LargeBinary(), nullable=True),
        sa.Column("source_sha256", sa.Text(), nullable=True),
        sa.Column("detected_type", sa.Text(), nullable=True),
        sa.Column("overall_band", sa.Text(), nullable=True),
        sa.Column("balance_score", sa.Integer(), nullable=True),  # 0-100, OPERATOR-ONLY
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column("rubric_version", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("attempt", sa.SmallInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("cost_credits", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "credit_transaction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("credit_transactions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("locale", sa.Text(), nullable=False, server_default="en"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("source in ('upload', 'paste')", name="contract_evaluations_source_valid"),
        sa.CheckConstraint(
            "status in ('pending', 'running', 'succeeded', 'failed')",
            name="contract_evaluations_status_valid",
        ),
    )
    op.create_index(
        "ix_contract_evaluations_user_created", "contract_evaluations", ["user_id", "created_at"]
    )
    op.create_index("ix_contract_evaluations_status", "contract_evaluations", ["status"])

    # ── seed the ai-agreements product (leads the catalogue) ──
    content = {
        "en": {
            "title": "AI Agreements",
            "what": "Reads a contract you already have, explains it in plain words, flags what is worth checking, and lets you sign it in the browser.",
            "who": "For owners who sign everyday agreements and want to understand one before they sign it.",
        },
        "it": {
            "title": "AI Agreements",
            "what": "Legge un contratto che hai già, lo spiega con parole semplici, segnala cosa vale la pena controllare e ti permette di firmarlo nel browser.",
            "who": "Per chi firma contratti di tutti i giorni e vuole capirli prima di firmare.",
        },
    }
    pricing = {"type": "flat", "credits": 80}
    # Routed to a dedicated page, not the generic run form, so the input_schema is empty by design.
    input_schema: dict = {"fields": []}
    match_facets = {
        "shapes": ["transform_drop_in"],
        "capabilities": ["agreement_understanding"],
        "min_volume_band": None,
        "requires_data_readiness": None,
        "requires_connectable_tools": False,
    }
    products = sa.table(
        "products",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("slug", sa.Text()),
        sa.column("content", postgresql.JSONB()),
        sa.column("pricing", postgresql.JSONB()),
        sa.column("input_schema", postgresql.JSONB()),
        sa.column("match_facets", postgresql.JSONB()),
        sa.column("is_active", sa.Boolean()),
        sa.column("sort_order", sa.Integer()),
    )
    op.execute(
        products.insert().values(
            id=uuid.uuid4(),
            slug="ai-agreements",
            content=sa.cast(sa.literal(json.dumps(content)), postgresql.JSONB),
            pricing=sa.cast(sa.literal(json.dumps(pricing)), postgresql.JSONB),
            input_schema=sa.cast(sa.literal(json.dumps(input_schema)), postgresql.JSONB),
            match_facets=sa.cast(sa.literal(json.dumps(match_facets)), postgresql.JSONB),
            is_active=True,
            sort_order=0,
        )
    )
    # The content generator steps back one slot so AI Agreements leads.
    op.execute(
        products.update().where(products.c.slug == "content-generator").values(sort_order=1)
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
    op.execute("UPDATE products SET sort_order = 0 WHERE slug = 'content-generator'")
    op.execute("DELETE FROM products WHERE slug = 'ai-agreements'")

    op.drop_index("ix_contract_evaluations_status", table_name="contract_evaluations")
    op.drop_index("ix_contract_evaluations_user_created", table_name="contract_evaluations")
    op.drop_table("contract_evaluations")

    op.drop_constraint("uq_agreement_signatures_role", "agreement_signatures", type_="unique")
    op.drop_constraint("agreement_signatures_role_valid", "agreement_signatures", type_="check")
    op.drop_column("agreement_signatures", "signer_role")
    op.create_unique_constraint(
        "agreement_signatures_agreement_id_key", "agreement_signatures", ["agreement_id"]
    )

    op.drop_index("ix_agreements_issuer_created", table_name="agreements")
    op.drop_constraint("agreements_status_valid", "agreements", type_="check")
    op.create_check_constraint(
        "agreements_status_valid", "agreements", "status in ('draft', 'sent', 'signed', 'void')"
    )
    op.drop_constraint("agreements_source_valid", "agreements", type_="check")
    op.drop_constraint("agreements_required_signers_valid", "agreements", type_="check")
    # document_html LEFT nullable on purpose (upload rows have no HTML).
    op.drop_column("agreements", "canonical_pdf_sha256")
    op.drop_column("agreements", "source_pdf")
    op.drop_column("agreements", "source")
    op.drop_column("agreements", "required_signers")
    op.drop_column("agreements", "issuer_user_id")
