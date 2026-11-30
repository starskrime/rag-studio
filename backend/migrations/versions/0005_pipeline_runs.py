"""pipeline runs, stage executions, events and outbox

Revision ID: 0005_pipeline_runs
Revises: 0004_config
Create Date: 2026-11-29 22:30:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_pipeline_runs"
down_revision = "0004_config"
branch_labels = None
depends_on = None

_RUN_STATUS = (
    "status IN ('pending', 'running', 'completed', 'failed', 'retrying', 'cancelled')"
)
_STAGE_STATUS = (
    "status IN ('pending', 'running', 'completed', 'skipped', 'failed', "
    "'retrying', 'cancelled')"
)
_STAGES = (
    "stage IN ('upload', 'partition', 'chunk', 'classify', 'summarize', "
    "'prepare_documents', 'embed', 'index', 'validate')"
)


def upgrade() -> None:
    op.create_table(
        "pipeline_runs",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("document_version_id", sa.String(), nullable=False),
        sa.Column("snapshot_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("cancel_requested", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("celery_task_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.CheckConstraint(_RUN_STATUS, name=op.f("ck_pipeline_runs_status")),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_versions.id"],
            name=op.f("fk_pipeline_runs_document_version_id_document_versions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"],
            ["run_snapshots.id"],
            name=op.f("fk_pipeline_runs_snapshot_id_run_snapshots"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pipeline_runs")),
        sa.UniqueConstraint(
            "idempotency_key", name=op.f("uq_pipeline_runs_idempotency_key")
        ),
    )
    op.create_index(
        op.f("ix_pipeline_runs_document_version_id"),
        "pipeline_runs",
        ["document_version_id"],
    )
    op.create_index(
        "ix_pipeline_runs_status_heartbeat_at",
        "pipeline_runs",
        ["status", "heartbeat_at"],
    )
    op.create_table(
        "stage_executions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("counts", sa.JSON(), nullable=True),
        sa.Column("artifact_refs", sa.JSON(), nullable=True),
        sa.Column("checkpoint", sa.JSON(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.CheckConstraint(_STAGES, name=op.f("ck_stage_executions_stage")),
        sa.CheckConstraint(_STAGE_STATUS, name=op.f("ck_stage_executions_status")),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["pipeline_runs.id"],
            name=op.f("fk_stage_executions_run_id_pipeline_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stage_executions")),
        sa.UniqueConstraint(
            "run_id",
            "stage",
            "attempt",
            name=op.f("uq_stage_executions_run_id_stage_attempt"),
        ),
    )
    op.create_index(op.f("ix_stage_executions_run_id"), "stage_executions", ["run_id"])
    op.create_table(
        "pipeline_events",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["pipeline_runs.id"],
            name=op.f("fk_pipeline_events_run_id_pipeline_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pipeline_events")),
        sa.UniqueConstraint(
            "run_id", "sequence", name=op.f("uq_pipeline_events_run_id_sequence")
        ),
    )
    op.create_table(
        "outbox",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'sent')", name=op.f("ck_outbox_status")
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["pipeline_runs.id"],
            name=op.f("fk_outbox_run_id_pipeline_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox")),
    )
    op.create_index(op.f("ix_outbox_run_id"), "outbox", ["run_id"])
    # Last, and no batch mode in this revision: a table rebuild drops triggers. The log is
    # append-only; no DELETE trigger so deleting a document still cascades. INSERT OR REPLACE
    # removes the clashing row without firing DELETE triggers, so a colliding insert aborts.
    op.execute(
        "CREATE TRIGGER pipeline_events_no_update BEFORE UPDATE ON pipeline_events "
        "BEGIN SELECT RAISE(ABORT, 'pipeline_events are immutable'); END"
    )
    op.execute(
        "CREATE TRIGGER pipeline_events_no_replace BEFORE INSERT ON pipeline_events "
        "WHEN EXISTS (SELECT 1 FROM pipeline_events WHERE id = NEW.id "
        "OR (run_id = NEW.run_id AND sequence = NEW.sequence)) "
        "BEGIN SELECT RAISE(ABORT, 'pipeline_events are immutable'); END"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER pipeline_events_no_replace")
    op.execute("DROP TRIGGER pipeline_events_no_update")
    op.drop_table("outbox")
    op.drop_table("pipeline_events")
    op.drop_table("stage_executions")
    op.drop_table("pipeline_runs")
