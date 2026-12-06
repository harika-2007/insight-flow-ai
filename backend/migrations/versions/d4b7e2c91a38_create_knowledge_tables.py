"""create knowledge tables

Revision ID: d4b7e2c91a38
Revises: c3d81f5a9b24
Create Date: 2026-12-06 16:05:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4b7e2c91a38"
down_revision: str | None = "c3d81f5a9b24"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("page_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("chunk_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("char_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("embedding_provider", sa.String(length=32), nullable=True),
        sa.Column("embedding_model", sa.String(length=64), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('processing', 'ready', 'failed')",
            name=op.f("ck_knowledge_documents_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_documents")),
    )
    op.create_index(
        op.f("ix_knowledge_documents_checksum"),
        "knowledge_documents",
        ["checksum"],
        unique=True,
    )
    op.create_index(
        op.f("ix_knowledge_documents_status"), "knowledge_documents", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_knowledge_documents_created_at"),
        "knowledge_documents",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "knowledge_query_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("question", sa.String(length=1000), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column(
            "grounded", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("citation_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("source_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("top_score", sa.Float(), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("embedding_provider", sa.String(length=32), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("total_tokens", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "status IN ('answered', 'insufficient_sources', 'no_sources', 'failed')",
            name=op.f("ck_knowledge_query_history_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_query_history")),
    )
    op.create_index(
        op.f("ix_knowledge_query_history_status"),
        "knowledge_query_history",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_query_history_created_at"),
        "knowledge_query_history",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_knowledge_query_history_created_at"),
        table_name="knowledge_query_history",
    )
    op.drop_index(
        op.f("ix_knowledge_query_history_status"), table_name="knowledge_query_history"
    )
    op.drop_table("knowledge_query_history")

    op.drop_index(
        op.f("ix_knowledge_documents_created_at"), table_name="knowledge_documents"
    )
    op.drop_index(op.f("ix_knowledge_documents_status"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_checksum"), table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
