"""partition_samples: a real partition of the first pages, for the setup preview

Revision ID: 0010_partition_samples
Revises: 0009_index_variants
Create Date: 2026-11-30 22:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0010_partition_samples"
down_revision = "0009_index_variants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "partition_samples",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("document_version_id", sa.String(), nullable=False),
        sa.Column("inputs_hash", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("pages_sampled", sa.Integer(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("counts", sa.JSON(), nullable=True),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'failed')",
            name=op.f("ck_partition_samples_status"),
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_versions.id"],
            name=op.f("fk_partition_samples_document_version_id_document_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_partition_samples")),
        sa.UniqueConstraint(
            "document_version_id",
            "inputs_hash",
            name=op.f("uq_partition_samples_document_version_id"),
        ),
    )


def downgrade() -> None:
    op.drop_table("partition_samples")
