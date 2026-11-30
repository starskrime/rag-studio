"""index_variants: immutable Chroma index variants, their records and lifecycle tables

Revision ID: 0009_index_variants
Revises: 0008_search_representations
Create Date: 2026-11-30 20:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_index_variants"
down_revision = "0008_search_representations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "index_variants",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("knowledge_base_id", sa.String(), nullable=False),
        sa.Column("index_variant_key", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("diagnostic", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("ingestion_snapshot_id", sa.String(), nullable=False),
        sa.Column("created_by_run_id", sa.String(), nullable=True),
        sa.Column("base_variant_id", sa.String(), nullable=True),
        sa.Column("source_manifest", sa.JSON(), nullable=False),
        sa.Column("source_manifest_hash", sa.String(), nullable=False),
        sa.Column("collection_name", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("embedding_model", sa.String(), nullable=False),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=False),
        sa.Column("distance_metric", sa.String(), nullable=False),
        sa.Column("embedding_params", sa.JSON(), nullable=False),
        sa.Column("usage", sa.JSON(), nullable=True),
        sa.Column("validation_report", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('building', 'ready', 'failed', 'purged')",
            name=op.f("ck_index_variants_status"),
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"],
            ["knowledge_bases.id"],
            name=op.f("fk_index_variants_knowledge_base_id_knowledge_bases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_snapshot_id"],
            ["run_snapshots.id"],
            name=op.f("fk_index_variants_ingestion_snapshot_id_run_snapshots"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_run_id"],
            ["pipeline_runs.id"],
            name=op.f("fk_index_variants_created_by_run_id_pipeline_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["base_variant_id"],
            ["index_variants.id"],
            name=op.f("fk_index_variants_base_variant_id_index_variants"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_index_variants")),
        sa.UniqueConstraint(
            "created_by_run_id", name=op.f("uq_index_variants_created_by_run_id")
        ),
        sa.UniqueConstraint(
            "collection_name", name=op.f("uq_index_variants_collection_name")
        ),
        sa.UniqueConstraint(
            "knowledge_base_id",
            "revision",
            name=op.f("uq_index_variants_knowledge_base_id"),
        ),
    )
    op.create_index(
        "uq_index_variants_building",
        "index_variants",
        ["knowledge_base_id", "index_variant_key"],
        unique=True,
        sqlite_where=sa.text("status = 'building'"),
    )
    op.create_table(
        "index_variant_documents",
        sa.Column("variant_id", sa.String(), nullable=False),
        sa.Column("document_version_id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["index_variants.id"],
            name=op.f("fk_index_variant_documents_variant_id_index_variants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "variant_id",
            "document_version_id",
            name=op.f("pk_index_variant_documents"),
        ),
    )
    op.create_table(
        "index_records",
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("chunk_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column("representation_type", sa.String(), nullable=True),
        sa.Column("document_json", sa.JSON(), nullable=True),
        sa.Column("embedding_input_hash", sa.String(), nullable=True),
        sa.Column("token_estimate", sa.Integer(), nullable=True),
        sa.Column("vector", sa.LargeBinary(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'indexed', 'skipped', 'failed')",
            name=op.f("ck_index_records_status"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["pipeline_runs.id"],
            name=op.f("fk_index_records_run_id_pipeline_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["chunk_id"],
            ["chunks.id"],
            name=op.f("fk_index_records_chunk_id_chunks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "chunk_id", name=op.f("pk_index_records")),
    )
    op.create_index(
        op.f("ix_index_records_embedding_input_hash"),
        "index_records",
        ["embedding_input_hash"],
    )
    op.create_table(
        "kb_chat_selection",
        sa.Column("knowledge_base_id", sa.String(), nullable=False),
        sa.Column("index_variant_id", sa.String(), nullable=False),
        sa.Column("selected_by", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "selected_by IN ('auto', 'user')",
            name=op.f("ck_kb_chat_selection_selected_by"),
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"],
            ["knowledge_bases.id"],
            name=op.f("fk_kb_chat_selection_knowledge_base_id_knowledge_bases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["index_variant_id"],
            ["index_variants.id"],
            name=op.f("fk_kb_chat_selection_index_variant_id_index_variants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("knowledge_base_id", name=op.f("pk_kb_chat_selection")),
    )
    op.create_table(
        "vector_cleanup_tasks",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("collection_name", sa.String(), nullable=False),
        sa.Column("where_json", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'done', 'failed')",
            name=op.f("ck_vector_cleanup_tasks_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vector_cleanup_tasks")),
    )


def downgrade() -> None:
    op.drop_table("vector_cleanup_tasks")
    op.drop_table("kb_chat_selection")
    op.drop_table("index_records")
    op.drop_table("index_variant_documents")
    op.drop_table("index_variants")
