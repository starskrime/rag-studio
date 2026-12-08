"""local_embedding_models: query and document prefixes from the model's prompts

Revision ID: 0017_local_embedding_prefixes
Revises: 0016_local_embedding_models
Create Date: 2026-12-07 18:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0017_local_embedding_prefixes"
down_revision = "0016_local_embedding_models"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in ("query_prefix", "document_prefix"):
        op.add_column(
            "local_embedding_models",
            sa.Column(name, sa.String(), nullable=False, server_default=""),
        )


def downgrade() -> None:
    with op.batch_alter_table("local_embedding_models") as batch:
        batch.drop_column("document_prefix")
        batch.drop_column("query_prefix")
