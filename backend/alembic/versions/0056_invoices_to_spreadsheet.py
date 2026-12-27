"""invoices_to_spreadsheet: the third product — drop invoices/receipts, get a running spreadsheet

Revision ID: 0056_invoices
Revises: 0055_ka_retrieval_ceiling_90
Create Date: 2026-06-22

Creates the three Invoices to Spreadsheet tables: invoice_stacks (the unit of work: one running sheet +
one remembered column template + one purpose), invoice_reads (one charged Claude-vision extraction per
dropped document, holding its candidate field values pre-confirm), and invoice_rows (the confirmed rows
appended to the stack's running sheet). Seeds the invoices-to-spreadsheet catalogue row (status
coming_soon; the operator promotes it; match_tags so the diagnostic can route to it) and the operator-tunable
app_settings (the price + the caps + the vision model). Engine = Claude's own vision,
no OCR, no non-Anthropic AI.

downgrade() drops the seeded settings, the product row, and the three tables (with their indexes).
"""
from __future__ import annotations

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0056_invoices"
down_revision: str | None = "0055_ka_retrieval_ceiling_90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Operator-set defaults (idempotently seeded; the operator tunes them later in app_settings). All numeric,
# stored as JSON numbers (CAST AS jsonb), matching the KA seed. The vision MODEL lives in
# config.py (settings.invoices_vision_model), like the other per-product models, not in app_settings.
_SETTINGS: dict[str, str] = {
    "invoices_read_credits": "3",            # per document read (the AI action); the owner pays
    "invoices_extract_max_tokens": "1200",   # output cap for the broad-pass extraction JSON
    "invoices_batch_max_documents": "50",    # per dropped batch (the bill-shock surface; pre-read confirm)
    "invoices_stacks_max": "40",             # per account (generous; a multi-client bookkeeper)
    "invoices_rows_max": "20000",            # per stack (a storage backstop, not a product limit)
    "invoices_columns_max": "30",            # per template
    "invoices_pdf_max_bytes": "10485760",    # 10 MiB per PDF
    "invoices_image_max_bytes": "20971520",  # 20 MiB per photo (a normal phone photo must never bounce)
    "invoices_pdf_max_pages": "15",
    "invoices_image_downscale_max_px": "2200",  # longest edge before the vision read (bounds image tokens)
    "invoices_stack_name_max_chars": "120",
    "invoices_column_label_max_chars": "60",
    "invoices_cell_max_chars": "500",
}


def upgrade() -> None:
    # ── invoice_stacks (the unit of work) ──
    op.create_table(
        "invoice_stacks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("template", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("rows_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_invoice_stacks_user_updated", "invoice_stacks", ["user_id", "updated_at"])

    # ── invoice_reads (one charged vision extraction per dropped document) ──
    op.create_table(
        "invoice_reads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "stack_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("invoice_stacks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("filename", sa.Text(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("extracted", postgresql.JSONB(), nullable=True),
        sa.Column("cost_credits", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "credit_transaction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("credit_transactions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("product_slug", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind in ('pdf','image')", name="invoice_reads_kind_valid"),
        sa.CheckConstraint(
            "status in ('pending','running','succeeded','failed')",
            name="invoice_reads_status_valid",
        ),
    )
    op.create_index("ix_invoice_reads_stack_batch", "invoice_reads", ["stack_id", "batch_id"])
    op.create_index("ix_invoice_reads_status", "invoice_reads", ["status"])
    op.create_index("ix_invoice_reads_user_created", "invoice_reads", ["user_id", "created_at"])

    # ── invoice_rows (the confirmed rows in the running sheet) ──
    op.create_table(
        "invoice_rows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "stack_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("invoice_stacks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_read_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("invoice_reads.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_invoice_rows_stack_ordinal", "invoice_rows", ["stack_id", "ordinal"])

    # ── seed the invoices-to-spreadsheet product (after knowledge-assistant) ──
    content = {
        "en": {
            "title": "Invoices to Spreadsheet",
            "what": (
                "Drop in your invoices or receipts and it reads them into a table you keep the columns you "
                "want. The rows fall into one running spreadsheet you can download or have emailed, and it "
                "remembers your columns so the next batch needs no setup."
            ),
            "who": (
                "For anyone who turns invoices or receipts into spreadsheet rows by hand, a bookkeeper, an "
                "admin, or an owner doing the books."
            ),
        },
    }
    # The real charge reads app_settings (per document read), not products.pricing; the flat 3 here is the
    # catalogue display only (the generic run 404s for this product).
    pricing = {"type": "flat", "credits": 3}
    input_schema: dict = {"fields": []}  # dedicated page, not the generic run form
    match_tags = [
        "turning invoices or receipts into spreadsheet rows",
        "typing invoice and receipt data into a spreadsheet by hand",
    ]
    products = sa.table(
        "products",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("slug", sa.Text()),
        sa.column("content", postgresql.JSONB()),
        sa.column("pricing", postgresql.JSONB()),
        sa.column("input_schema", postgresql.JSONB()),
        sa.column("match_tags", postgresql.JSONB()),
        sa.column("is_active", sa.Boolean()),
        sa.column("status", sa.Text()),
        sa.column("sort_order", sa.Integer()),
    )
    op.execute(
        products.insert().values(
            id=uuid.uuid4(),
            slug="invoices-to-spreadsheet",
            content=sa.cast(sa.literal(json.dumps(content)), postgresql.JSONB),
            pricing=sa.cast(sa.literal(json.dumps(pricing)), postgresql.JSONB),
            input_schema=sa.cast(sa.literal(json.dumps(input_schema)), postgresql.JSONB),
            match_tags=sa.cast(sa.literal(json.dumps(match_tags)), postgresql.JSONB),
            is_active=True,
            status="coming_soon",  # operator promotes to beta/live from /admin
            sort_order=3,
        )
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
    op.execute("DELETE FROM products WHERE slug = 'invoices-to-spreadsheet'")

    op.drop_index("ix_invoice_rows_stack_ordinal", table_name="invoice_rows")
    op.drop_table("invoice_rows")

    op.drop_index("ix_invoice_reads_user_created", table_name="invoice_reads")
    op.drop_index("ix_invoice_reads_status", table_name="invoice_reads")
    op.drop_index("ix_invoice_reads_stack_batch", table_name="invoice_reads")
    op.drop_table("invoice_reads")

    op.drop_index("ix_invoice_stacks_user_updated", table_name="invoice_stacks")
    op.drop_table("invoice_stacks")
