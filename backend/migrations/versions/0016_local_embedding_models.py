"""local_embedding_models: Hugging Face embedding models downloaded into hf_models

Revision ID: 0016_local_embedding_models
Revises: 0015_evaluation_metrics
Create Date: 2026-12-07 12:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0016_local_embedding_models"
down_revision = "0015_evaluation_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "local_embedding_models",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("repo_id", sa.String(), nullable=False),
        sa.Column("revision", sa.String(), nullable=False),
        sa.Column("catalog_id", sa.String(), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("max_input_tokens", sa.Integer(), nullable=False),
        sa.Column("license", sa.String(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("progress_bytes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'downloading', 'ready', 'failed', 'deleting')",
            name=op.f("ck_local_embedding_models_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_local_embedding_models")),
        sa.UniqueConstraint(
            "repo_id", "revision", name=op.f("uq_local_embedding_models_repo_id")
        ),
    )


def downgrade() -> None:
    op.drop_table("local_embedding_models")
