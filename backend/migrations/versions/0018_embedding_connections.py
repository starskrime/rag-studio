"""embedding_connections: user-hosted OpenAI-compatible embedding servers

Revision ID: 0018_embedding_connections
Revises: 0017_local_embedding_prefixes
Create Date: 2026-12-08 12:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0018_embedding_connections"
down_revision = "0017_local_embedding_prefixes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "embedding_connections",
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("base_url", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("api_key", sa.String(), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("max_input_tokens", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_embedding_connections")),
    )


def downgrade() -> None:
    op.drop_table("embedding_connections")
