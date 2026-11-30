"""prompts

Revision ID: 0003_prompts
Revises: 0002_documents
Create Date: 2026-11-29 19:02:11.204518
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_prompts"
down_revision = "0002_documents"
branch_labels = None
depends_on = None

_PURPOSES = "purpose IN ('search_text', 'query_rewrite', 'answer', 'eval_judge')"


def upgrade() -> None:
    op.create_table(
        "prompts",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("purpose", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("name_key", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("seed_key", sa.String(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_PURPOSES, name=op.f("ck_prompts_purpose")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prompts")),
        sa.UniqueConstraint(
            "purpose", "name_key", name=op.f("uq_prompts_purpose_name_key")
        ),
        sa.UniqueConstraint("seed_key", name=op.f("uq_prompts_seed_key")),
    )
    op.create_table(
        "prompt_versions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("prompt_id", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.String(), nullable=True),
        sa.Column("template", sa.JSON(), nullable=False),
        sa.Column("variable_schema", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["prompt_versions.id"],
            name=op.f("fk_prompt_versions_parent_id_prompt_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["prompt_id"],
            ["prompts.id"],
            name=op.f("fk_prompt_versions_prompt_id_prompts"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prompt_versions")),
        sa.UniqueConstraint(
            "prompt_id", "revision", name=op.f("uq_prompt_versions_prompt_id_revision")
        ),
    )
    op.create_index(
        op.f("ix_prompt_versions_prompt_id"), "prompt_versions", ["prompt_id"]
    )
    op.create_table(
        "prompt_defaults",
        sa.Column("purpose", sa.String(), nullable=False),
        sa.Column("prompt_version_id", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_PURPOSES, name=op.f("ck_prompt_defaults_purpose")),
        sa.ForeignKeyConstraint(
            ["prompt_version_id"],
            ["prompt_versions.id"],
            name=op.f("fk_prompt_defaults_prompt_version_id_prompt_versions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("purpose", name=op.f("pk_prompt_defaults")),
    )
    # Last, and no batch mode anywhere in this revision: a table rebuild drops triggers.
    for event in ("update", "delete"):
        op.execute(
            f"CREATE TRIGGER prompt_versions_no_{event} BEFORE {event.upper()} "
            "ON prompt_versions BEGIN "
            "SELECT RAISE(ABORT, 'prompt_versions are immutable'); END"
        )
    # INSERT OR REPLACE deletes the clashing row without firing DELETE triggers, so
    # an insert that collides on id or (prompt_id, revision) must abort up front.
    op.execute(
        "CREATE TRIGGER prompt_versions_no_replace BEFORE INSERT ON prompt_versions "
        "WHEN EXISTS (SELECT 1 FROM prompt_versions WHERE id = NEW.id "
        "OR (prompt_id = NEW.prompt_id AND revision = NEW.revision)) BEGIN "
        "SELECT RAISE(ABORT, 'prompt_versions are immutable'); END"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER prompt_versions_no_replace")
    op.execute("DROP TRIGGER prompt_versions_no_delete")
    op.execute("DROP TRIGGER prompt_versions_no_update")
    op.drop_table("prompt_defaults")
    op.drop_index(op.f("ix_prompt_versions_prompt_id"), "prompt_versions")
    op.drop_table("prompt_versions")
    op.drop_table("prompts")
