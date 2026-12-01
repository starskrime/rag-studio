"""evaluation_datasets, dataset_versions, evaluation_cases: immutable versioned evaluation datasets

Revision ID: 0013_evaluation_datasets
Revises: 0012_conversations
Create Date: 2026-12-01 16:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_evaluation_datasets"
down_revision = "0012_conversations"
branch_labels = None
depends_on = None

_MODALITY = (
    "modality IN ('text', 'diagram', 'formula', 'table', 'cross_section', "
    "'mixed', 'none')"
)
_DIFFICULTY = "difficulty IN ('easy', 'medium', 'hard')"


def upgrade() -> None:
    op.create_table(
        "evaluation_datasets",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_datasets")),
        sa.UniqueConstraint("name", name=op.f("uq_evaluation_datasets_name")),
    )
    op.create_table(
        "dataset_versions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("dataset_id", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("parent_version_id", sa.String(), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("source_manifest", sa.JSON(), nullable=False),
        sa.Column("rubric", sa.JSON(), nullable=False),
        sa.Column("note", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision >= 1", name=op.f("ck_dataset_versions_revision")),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["evaluation_datasets.id"],
            name=op.f("fk_dataset_versions_dataset_id_evaluation_datasets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["parent_version_id"],
            ["dataset_versions.id"],
            name=op.f("fk_dataset_versions_parent_version_id_dataset_versions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_versions")),
        sa.UniqueConstraint(
            "dataset_id",
            "content_hash",
            name=op.f("uq_dataset_versions_dataset_id_content_hash"),
        ),
        sa.UniqueConstraint(
            "dataset_id",
            "revision",
            name=op.f("uq_dataset_versions_dataset_id_revision"),
        ),
    )
    op.create_index(
        op.f("ix_dataset_versions_dataset_id"), "dataset_versions", ["dataset_id"]
    )
    op.create_table(
        "evaluation_cases",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("version_id", sa.String(), nullable=False),
        sa.Column("case_id", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question", sa.String(), nullable=False),
        sa.Column("expected_answer", sa.String(), nullable=False),
        sa.Column("answer_criteria", sa.JSON(), nullable=False),
        sa.Column("evidence_anchors", sa.JSON(), nullable=False),
        sa.Column("modality", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("difficulty", sa.String(), nullable=False),
        sa.Column("answerable", sa.Boolean(), nullable=False),
        sa.Column("parent_case_id", sa.String(), nullable=True),
        sa.CheckConstraint(_MODALITY, name=op.f("ck_evaluation_cases_modality")),
        sa.CheckConstraint(_DIFFICULTY, name=op.f("ck_evaluation_cases_difficulty")),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["dataset_versions.id"],
            name=op.f("fk_evaluation_cases_version_id_dataset_versions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_cases")),
        sa.UniqueConstraint(
            "version_id",
            "case_id",
            name=op.f("uq_evaluation_cases_version_id_case_id"),
        ),
        sa.UniqueConstraint(
            "version_id",
            "position",
            name=op.f("uq_evaluation_cases_version_id_position"),
        ),
    )
    op.create_index(
        op.f("ix_evaluation_cases_version_id"), "evaluation_cases", ["version_id"]
    )
    # Last, and no batch mode anywhere in this revision: a table rebuild drops triggers.
    # INSERT OR REPLACE deletes the clashing row without firing DELETE triggers, so an
    # insert that collides on id or a natural key must abort up front.
    for table, natural_keys in (
        (
            "dataset_versions",
            (
                "(dataset_id = NEW.dataset_id AND revision = NEW.revision) "
                "OR (dataset_id = NEW.dataset_id AND content_hash = NEW.content_hash)"
            ),
        ),
        (
            "evaluation_cases",
            (
                "(version_id = NEW.version_id AND case_id = NEW.case_id) "
                "OR (version_id = NEW.version_id AND position = NEW.position)"
            ),
        ),
    ):
        for event in ("update", "delete"):
            op.execute(
                f"CREATE TRIGGER {table}_no_{event} BEFORE {event.upper()} "
                f"ON {table} BEGIN "
                f"SELECT RAISE(ABORT, '{table} are immutable'); END"
            )
        op.execute(
            f"CREATE TRIGGER {table}_no_replace BEFORE INSERT ON {table} "
            f"WHEN EXISTS (SELECT 1 FROM {table} WHERE id = NEW.id "
            f"OR {natural_keys}) BEGIN "
            f"SELECT RAISE(ABORT, '{table} are immutable'); END"
        )


def downgrade() -> None:
    for table in ("evaluation_cases", "dataset_versions"):
        for event in ("replace", "delete", "update"):
            op.execute(f"DROP TRIGGER {table}_no_{event}")
    op.drop_index(op.f("ix_evaluation_cases_version_id"), "evaluation_cases")
    op.drop_table("evaluation_cases")
    op.drop_index(op.f("ix_dataset_versions_dataset_id"), "dataset_versions")
    op.drop_table("dataset_versions")
    op.drop_table("evaluation_datasets")
