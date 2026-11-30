"""config profiles, versions and run snapshots

Revision ID: 0004_config
Revises: 0003_prompts
Create Date: 2026-11-29 21:10:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_config"
down_revision = "0003_prompts"
branch_labels = None
depends_on = None

_KINDS = "kind IN ('ingestion', 'retrieval', 'generation', 'judge')"


def upgrade() -> None:
    op.create_table(
        "config_profiles",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("parent_profile_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_profile_id"],
            ["config_profiles.id"],
            name=op.f("fk_config_profiles_parent_profile_id_config_profiles"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_config_profiles")),
        sa.UniqueConstraint("name", name=op.f("uq_config_profiles_name")),
    )
    op.create_table(
        "config_versions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("profile_id", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("parent_version_id", sa.String(), nullable=True),
        sa.Column("effective", sa.JSON(), nullable=False),
        sa.Column("hash", sa.String(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_version_id"],
            ["config_versions.id"],
            name=op.f("fk_config_versions_parent_version_id_config_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["config_profiles.id"],
            name=op.f("fk_config_versions_profile_id_config_profiles"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_config_versions")),
        sa.UniqueConstraint(
            "profile_id",
            "revision",
            name=op.f("uq_config_versions_profile_id_revision"),
        ),
    )
    op.create_index(
        op.f("ix_config_versions_profile_id"), "config_versions", ["profile_id"]
    )
    op.create_table(
        "run_snapshots",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("canonical", sa.JSON(), nullable=False),
        sa.Column("hash", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_KINDS, name=op.f("ck_run_snapshots_kind")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_run_snapshots")),
        sa.UniqueConstraint("kind", "hash", name=op.f("uq_run_snapshots_kind_hash")),
    )
    # Last, and no batch mode anywhere in this revision: a table rebuild drops triggers.
    # INSERT OR REPLACE deletes the clashing row without firing DELETE triggers, so an
    # insert that collides on id or the natural key must abort up front.
    for table, natural_key in (
        ("config_versions", "profile_id = NEW.profile_id AND revision = NEW.revision"),
        ("run_snapshots", "kind = NEW.kind AND hash = NEW.hash"),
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
            f"OR ({natural_key})) BEGIN "
            f"SELECT RAISE(ABORT, '{table} are immutable'); END"
        )


def downgrade() -> None:
    for table in ("run_snapshots", "config_versions"):
        for event in ("replace", "delete", "update"):
            op.execute(f"DROP TRIGGER {table}_no_{event}")
    op.drop_table("run_snapshots")
    op.drop_index(op.f("ix_config_versions_profile_id"), "config_versions")
    op.drop_table("config_versions")
    op.drop_table("config_profiles")
