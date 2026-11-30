"""search_representations: the searchable text of every chunk, with its AI call record

Revision ID: 0008_search_representations
Revises: 0007_chunks
Create Date: 2026-11-30 18:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_search_representations"
down_revision = "0007_chunks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "search_representations",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("chunk_id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("representation_type", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("skip_reason", sa.String(), nullable=True),
        sa.Column("search_text", sa.String(), nullable=True),
        sa.Column("formula_transcriptions", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("model", sa.String(), nullable=True),
        sa.Column("provider_model", sa.String(), nullable=True),
        sa.Column("prompt_version_id", sa.String(), nullable=True),
        sa.Column("prompt_hash", sa.String(), nullable=True),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("ai_input", sa.JSON(), nullable=True),
        sa.Column("ai_output", sa.JSON(), nullable=True),
        sa.Column("usage", sa.JSON(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("cost", sa.Double(), nullable=True),
        sa.Column("currency", sa.String(), nullable=True),
        sa.Column("cache_key", sa.String(), nullable=False),
        sa.Column("cache_hit", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("cache_source_id", sa.String(), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.Column("vector_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "representation_type IN ('original_text', 'ai_search_text')",
            name=op.f("ck_search_representations_representation_type"),
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'skipped', 'failed')",
            name=op.f("ck_search_representations_status"),
        ),
        sa.CheckConstraint(
            "skip_reason IS NULL OR skip_reason IN "
            "('text_only', 'empty', 'diagnostic_raw_text', 'diagnostic_no_text')",
            name=op.f("ck_search_representations_skip_reason"),
        ),
        sa.ForeignKeyConstraint(
            ["chunk_id"],
            ["chunks.id"],
            name=op.f("fk_search_representations_chunk_id_chunks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["pipeline_runs.id"],
            name=op.f("fk_search_representations_run_id_pipeline_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_search_representations")),
        sa.UniqueConstraint(
            "chunk_id", name=op.f("uq_search_representations_chunk_id")
        ),
    )
    op.create_index(
        "ix_search_representations_run_id_status",
        "search_representations",
        ["run_id", "status"],
    )
    op.create_index(
        "ix_search_representations_cache_key", "search_representations", ["cache_key"]
    )


def downgrade() -> None:
    op.drop_table("search_representations")
