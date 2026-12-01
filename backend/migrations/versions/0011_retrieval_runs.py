"""retrieval_runs: one persisted retrieval execution with its candidates, sources and effective config

Revision ID: 0011_retrieval_runs
Revises: 0010_partition_samples
Create Date: 2026-12-01 12:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0011_retrieval_runs"
down_revision = "0010_partition_samples"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "retrieval_runs",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("message_id", sa.String(), nullable=True),
        sa.Column("knowledge_base_id", sa.String(), nullable=False),
        sa.Column("index_variant_id", sa.String(), nullable=False),
        sa.Column("query", sa.String(), nullable=False),
        sa.Column("rewritten_query", sa.String(), nullable=True),
        sa.Column("rewrite_status", sa.String(), nullable=False),
        sa.Column("rewrite_prompt_version_id", sa.String(), nullable=True),
        sa.Column("rewrite_usage", sa.JSON(), nullable=True),
        sa.Column("embedding_model", sa.String(), nullable=False),
        sa.Column("embedding_tokens_estimated", sa.Integer(), nullable=False),
        sa.Column("metric", sa.JSON(), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("score_threshold", sa.Double(), nullable=True),
        sa.Column("candidates", sa.JSON(), nullable=False),
        sa.Column("selected_sources", sa.JSON(), nullable=False),
        sa.Column("budgets", sa.JSON(), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("retrieval_snapshot_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "rewrite_status IN ('disabled', 'no_history', 'rewritten', 'failed_fallback')",
            name=op.f("ck_retrieval_runs_rewrite_status"),
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'failed')",
            name=op.f("ck_retrieval_runs_status"),
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"],
            ["knowledge_bases.id"],
            name=op.f("fk_retrieval_runs_knowledge_base_id_knowledge_bases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["index_variant_id"],
            ["index_variants.id"],
            name=op.f("fk_retrieval_runs_index_variant_id_index_variants"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["retrieval_snapshot_id"],
            ["run_snapshots.id"],
            name=op.f("fk_retrieval_runs_retrieval_snapshot_id_run_snapshots"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_runs")),
    )
    op.create_index(
        op.f("ix_retrieval_runs_message_id"),
        "retrieval_runs",
        ["message_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_retrieval_runs_knowledge_base_id"),
        "retrieval_runs",
        ["knowledge_base_id"],
    )
    op.create_index(
        op.f("ix_retrieval_runs_created_at"), "retrieval_runs", ["created_at"]
    )


def downgrade() -> None:
    op.drop_table("retrieval_runs")
