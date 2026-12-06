"""create sql query history

Revision ID: c3d81f5a9b24
Revises: 971945b5562b
Create Date: 2026-12-06 13:40:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3d81f5a9b24"
down_revision: str | None = "971945b5562b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sql_query_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("question", sa.String(length=1000), nullable=False),
        sa.Column("sql", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("intent", sa.String(length=32), nullable=True),
        sa.Column("row_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("chart_type", sa.String(length=16), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('succeeded', 'rejected', 'out_of_scope', 'failed')",
            name=op.f("ck_sql_query_history_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sql_query_history")),
    )
    op.create_index(
        op.f("ix_sql_query_history_status"), "sql_query_history", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_sql_query_history_created_at"),
        "sql_query_history",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_sql_query_history_created_at"), table_name="sql_query_history")
    op.drop_index(op.f("ix_sql_query_history_status"), table_name="sql_query_history")
    op.drop_table("sql_query_history")
