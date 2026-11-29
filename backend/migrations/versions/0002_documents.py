"""documents

Revision ID: 0002_documents
Revises: 0001_knowledge_bases
Create Date: 2026-11-29 17:11:11.368861
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_documents"
down_revision = "0001_knowledge_bases"
branch_labels = None
depends_on = None

_STATUSES = "status IN ('uploaded', 'processing', 'ready', 'failed')"


def upgrade() -> None:
    # documents.active_version_id points at document_versions, created next; SQLite
    # resolves a forward reference when the constraint is used.
    op.create_table(
        "documents",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("knowledge_base_id", sa.String(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("format", sa.String(), nullable=False),
        sa.Column("checksum", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("source_uri", sa.String(), nullable=True),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("active_version_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "format IN ('pdf', 'docx', 'html', 'txt')",
            name=op.f("ck_documents_format"),
        ),
        sa.CheckConstraint(_STATUSES, name=op.f("ck_documents_status")),
        sa.CheckConstraint(
            "(format = 'pdf') = (page_count IS NOT NULL)",
            name=op.f("ck_documents_page_count_pdf_only"),
        ),
        sa.ForeignKeyConstraint(
            ["active_version_id"],
            ["document_versions.id"],
            name=op.f("fk_documents_active_version_id_document_versions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"],
            ["knowledge_bases.id"],
            name=op.f("fk_documents_knowledge_base_id_knowledge_bases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documents")),
        sa.UniqueConstraint(
            "knowledge_base_id", "checksum", name=op.f("uq_documents_kb_checksum")
        ),
    )
    op.create_table(
        "document_versions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("document_id", sa.String(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_STATUSES, name=op.f("ck_document_versions_status")),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_versions_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_versions")),
        sa.UniqueConstraint(
            "document_id",
            "version_number",
            name=op.f("uq_document_versions_doc_number"),
        ),
    )


def downgrade() -> None:
    op.drop_table("document_versions")
    op.drop_table("documents")
