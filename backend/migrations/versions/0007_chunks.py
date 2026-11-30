"""chunks: the canonical original chunks of one pipeline run

Revision ID: 0007_chunks
Revises: 0006_artifacts
Create Date: 2026-11-30 12:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_chunks"
down_revision = "0006_artifacts"
branch_labels = None
depends_on = None

# Everything the chunk stage wrote; classify may change only modalities, summarization_required,
# classification, status and skip_reason.
_ORIGINAL = (
    "id, run_id, document_version_id, ordinal, strategy, section_title, section_path, "
    "original_text, pages, page_start, page_end, source_elements, asset_refs, table_html, "
    "bboxes, association, content_hash, params, created_at"
)


def upgrade() -> None:
    op.create_table(
        "chunks",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("document_version_id", sa.String(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("strategy", sa.String(), nullable=False),
        sa.Column("section_title", sa.String(), nullable=True),
        sa.Column("section_path", sa.JSON(), nullable=False),
        sa.Column("original_text", sa.String(), nullable=False),
        sa.Column("pages", sa.JSON(), nullable=False),
        sa.Column("page_start", sa.Integer(), nullable=True),
        sa.Column("page_end", sa.Integer(), nullable=True),
        sa.Column("source_elements", sa.JSON(), nullable=False),
        sa.Column("asset_refs", sa.JSON(), nullable=False),
        sa.Column("table_html", sa.String(), nullable=True),
        sa.Column("bboxes", sa.JSON(), nullable=False),
        sa.Column("association", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("modalities", sa.JSON(), nullable=True),
        sa.Column("summarization_required", sa.Boolean(), nullable=True),
        sa.Column("classification", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("skip_reason", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('chunked', 'classified', 'skipped')",
            name=op.f("ck_chunks_status"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["pipeline_runs.id"],
            name=op.f("fk_chunks_run_id_pipeline_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_versions.id"],
            name=op.f("fk_chunks_document_version_id_document_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chunks")),
        sa.UniqueConstraint("run_id", "ordinal", name="uq_chunks_run_id_ordinal"),
    )
    op.create_index(op.f("ix_chunks_run_id"), "chunks", ["run_id"])
    op.create_index(
        op.f("ix_chunks_document_version_id"), "chunks", ["document_version_id"]
    )
    # DELETE stays allowed (rerun, cascades); originals are never edited or replaced (invariant 6)
    op.execute(
        f"CREATE TRIGGER chunks_original_immutable BEFORE UPDATE OF {_ORIGINAL} ON chunks "
        "BEGIN SELECT RAISE(ABORT, 'chunk originals are immutable'); END"
    )
    op.execute(
        "CREATE TRIGGER chunks_no_replace BEFORE INSERT ON chunks "
        "WHEN EXISTS (SELECT 1 FROM chunks WHERE id = NEW.id) "
        "BEGIN SELECT RAISE(ABORT, 'chunks are immutable'); END"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER chunks_no_replace")
    op.execute("DROP TRIGGER chunks_original_immutable")
    op.drop_table("chunks")
