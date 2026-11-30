"""artifacts: files a stage produced for a document version

Revision ID: 0006_artifacts
Revises: 0005_pipeline_runs
Create Date: 2026-11-29 23:30:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_artifacts"
down_revision = "0005_pipeline_runs"
branch_labels = None
depends_on = None

_KIND = (
    "kind IN ('raw_partition_json', 'elements_enriched', 'image', "
    "'table_image', 'formula_crop')"
)


def upgrade() -> None:
    op.create_table(
        "artifacts",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("document_version_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("relative_path", sa.String(), nullable=False),
        sa.Column("mime", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("bytes", sa.Integer(), nullable=False),
        sa.Column("width_px", sa.Integer(), nullable=True),
        sa.Column("height_px", sa.Integer(), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("element_id", sa.String(), nullable=True),
        sa.Column("bbox_pts", sa.JSON(), nullable=True),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_KIND, name=op.f("ck_artifacts_kind")),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["pipeline_runs.id"],
            name=op.f("fk_artifacts_run_id_pipeline_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_versions.id"],
            name=op.f("fk_artifacts_document_version_id_document_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_artifacts")),
    )
    op.create_index("ix_artifacts_run_id_kind", "artifacts", ["run_id", "kind"])
    op.create_index(
        op.f("ix_artifacts_document_version_id"), "artifacts", ["document_version_id"]
    )
    # DELETE stays allowed (rerun, cascades); a changed or replaced row would break its sha256
    op.execute(
        "CREATE TRIGGER artifacts_no_update BEFORE UPDATE ON artifacts "
        "BEGIN SELECT RAISE(ABORT, 'artifacts are immutable'); END"
    )
    op.execute(
        "CREATE TRIGGER artifacts_no_replace BEFORE INSERT ON artifacts "
        "WHEN EXISTS (SELECT 1 FROM artifacts WHERE id = NEW.id) "
        "BEGIN SELECT RAISE(ABORT, 'artifacts are immutable'); END"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER artifacts_no_replace")
    op.execute("DROP TRIGGER artifacts_no_update")
    op.drop_table("artifacts")
