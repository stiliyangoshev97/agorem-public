"""agreements: agreements + agreement_signatures (in-browser eIDAS simple e-signature)

Revision ID: 0009_agreements
Revises: 0008_products
Create Date: 2026-06-03

An Agreement freezes document_html + document_sha256 at issue and holds the bcrypt hash of a single-use,
time-limited sign token. The signer (verified email == recipient_email) signs in-browser; an immutable
agreement_signatures row (1:1, ON DELETE RESTRICT) records the eIDAS evidence: verified signer email,
typed name, the frozen document hash actually signed, timestamp, and supporting ip/user-agent.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import CITEXT, INET

revision: str = "0009_agreements"
down_revision: str | None = "0008_products"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agreements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("recipient_email", CITEXT(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("locale", sa.Text(), nullable=False, server_default="en"),
        sa.Column("document_html", sa.Text(), nullable=False),
        sa.Column("document_sha256", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("sign_token_hash", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status in ('draft','sent','signed','void')", name="agreements_status_valid"),
    )
    op.create_index("ix_agreements_user_created", "agreements", ["user_id", "created_at"])
    op.create_index("ix_agreements_recipient_status", "agreements", ["recipient_email", "status"])

    op.create_table(
        "agreement_signatures",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "agreement_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("agreements.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("signer_email", CITEXT(), nullable=False),
        sa.Column("signer_name", sa.Text(), nullable=False),
        sa.Column("document_sha256", sa.Text(), nullable=False),
        sa.Column("signed_pdf_path", sa.Text(), nullable=True),
        sa.Column("ip_address", INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("agreement_signatures")
    op.drop_index("ix_agreements_recipient_status", table_name="agreements")
    op.drop_index("ix_agreements_user_created", table_name="agreements")
    op.drop_table("agreements")
