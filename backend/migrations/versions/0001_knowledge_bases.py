"""knowledge_bases

Revision ID: 0001_knowledge_bases
Revises:
Create Date: 2026-11-29 16:20:02.745620
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_knowledge_bases"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_bases",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("name_key", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_bases")),
        sa.UniqueConstraint("name_key", name=op.f("uq_knowledge_bases_name_key")),
    )


def downgrade() -> None:
    op.drop_table("knowledge_bases")
