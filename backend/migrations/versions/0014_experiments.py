"""experiments, experiment_variants, evaluation_runs, evaluation_results, experiment_events

Revision ID: 0014_experiments
Revises: 0013_evaluation_datasets
Create Date: 2026-12-01 18:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0014_experiments"
down_revision = "0013_evaluation_datasets"
branch_labels = None
depends_on = None

_EXPERIMENT_STATUS = (
    "status IN ('draft', 'queued', 'running', 'completed', "
    "'completed_with_failures', 'cancelled', 'budget_stopped', 'failed')"
)
_RUN_STATUS = (
    "status IN ('pending', 'running', 'completed', 'completed_with_failures', "
    "'cancelled')"
)
_RESULT_STATUS = "status IN ('pending', 'running', 'succeeded', 'failed', 'cancelled')"
_FROZEN = (
    "manifest",
    "manifest_hash",
    "dataset_version_id",
    "source_manifest_hash",
    "repetitions",
    "case_concurrency",
    "include_followups",
    "cost_ceiling_usd",
    "max_llm_calls",
    "name",
    "idempotency_key",
    "created_at",
)
_TRIGGER_NAMES = (
    "experiment_variants_no_update",
    "experiment_variants_no_delete",
    "experiment_variants_no_replace",
    "experiments_frozen_columns",
    "experiments_no_delete",
    "experiments_no_replace",
    "experiment_events_no_update",
    "experiment_events_no_delete",
    "experiment_events_no_replace",
)


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_{table}_{column}_{target}"),
        ondelete="RESTRICT",
    )


def _ts(name: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "experiments",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("dataset_version_id", sa.String(), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("manifest_hash", sa.String(length=64), nullable=False),
        sa.Column("source_manifest_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("repetitions", sa.Integer(), nullable=False),
        sa.Column("case_concurrency", sa.Integer(), nullable=False),
        sa.Column("include_followups", sa.Boolean(), nullable=False),
        sa.Column("cost_ceiling_usd", sa.String(), nullable=True),
        sa.Column("max_llm_calls", sa.Integer(), nullable=False),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("idempotency_key", sa.String(), nullable=True),
        _ts("created_at", nullable=False),
        _ts("started_at"),
        _ts("finished_at"),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.CheckConstraint(_EXPERIMENT_STATUS, name=op.f("ck_experiments_status")),
        sa.CheckConstraint(
            "repetitions BETWEEN 1 AND 5", name=op.f("ck_experiments_repetitions")
        ),
        sa.CheckConstraint(
            "case_concurrency >= 1", name=op.f("ck_experiments_case_concurrency")
        ),
        sa.CheckConstraint(
            "max_llm_calls >= 1", name=op.f("ck_experiments_max_llm_calls")
        ),
        _fk("experiments", "dataset_version_id", "dataset_versions"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_experiments")),
        sa.UniqueConstraint(
            "idempotency_key", name=op.f("uq_experiments_idempotency_key")
        ),
    )
    op.create_index(
        op.f("ix_experiments_dataset_version_id"),
        "experiments",
        ["dataset_version_id"],
    )
    op.create_index(
        "ix_experiments_status_created_at", "experiments", ["status", "created_at"]
    )
    op.create_table(
        "experiment_variants",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("experiment_id", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("index_variant_id", sa.String(), nullable=False),
        sa.Column("retrieval_snapshot_id", sa.String(), nullable=False),
        sa.Column("generation_snapshot_id", sa.String(), nullable=False),
        sa.Column("judge_snapshot_id", sa.String(), nullable=False),
        sa.Column("factors", sa.JSON(), nullable=False),
        _fk("experiment_variants", "experiment_id", "experiments"),
        _fk("experiment_variants", "index_variant_id", "index_variants"),
        _fk("experiment_variants", "retrieval_snapshot_id", "run_snapshots"),
        _fk("experiment_variants", "generation_snapshot_id", "run_snapshots"),
        _fk("experiment_variants", "judge_snapshot_id", "run_snapshots"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_experiment_variants")),
        sa.UniqueConstraint(
            "experiment_id",
            "label",
            name=op.f("uq_experiment_variants_experiment_id_label"),
        ),
        sa.UniqueConstraint(
            "experiment_id",
            "index_variant_id",
            "retrieval_snapshot_id",
            "generation_snapshot_id",
            name=op.f("uq_experiment_variants_experiment_id_index_variant_id"),
        ),
    )
    op.create_index(
        op.f("ix_experiment_variants_experiment_id"),
        "experiment_variants",
        ["experiment_id"],
    )
    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("experiment_id", sa.String(), nullable=False),
        sa.Column("experiment_variant_id", sa.String(), nullable=False),
        sa.Column("repetition", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        _ts("started_at"),
        _ts("finished_at"),
        sa.CheckConstraint(_RUN_STATUS, name=op.f("ck_evaluation_runs_status")),
        _fk("evaluation_runs", "experiment_id", "experiments"),
        _fk("evaluation_runs", "experiment_variant_id", "experiment_variants"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_runs")),
        sa.UniqueConstraint(
            "experiment_variant_id",
            "repetition",
            name=op.f("uq_evaluation_runs_experiment_variant_id_repetition"),
        ),
    )
    op.create_index(
        op.f("ix_evaluation_runs_experiment_id"), "evaluation_runs", ["experiment_id"]
    )
    op.create_table(
        "evaluation_results",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("evaluation_run_id", sa.String(), nullable=False),
        sa.Column("experiment_id", sa.String(), nullable=False),
        sa.Column("experiment_variant_id", sa.String(), nullable=False),
        sa.Column("repetition", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.JSON(), nullable=False),
        sa.Column("question_sent", sa.String(), nullable=True),
        sa.Column("history_sent", sa.JSON(), nullable=True),
        sa.Column("rewritten_query", sa.String(), nullable=True),
        sa.Column("answer", sa.String(), nullable=True),
        sa.Column("candidates", sa.JSON(), nullable=True),
        sa.Column("selected_sources", sa.JSON(), nullable=True),
        sa.Column("citations", sa.JSON(), nullable=True),
        sa.Column("trace_ref", sa.JSON(), nullable=True),
        sa.Column("usage", sa.JSON(), nullable=True),
        sa.Column("retrieval_ms", sa.Integer(), nullable=True),
        sa.Column("generation_ms", sa.Integer(), nullable=True),
        sa.Column("total_ms", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.String(), nullable=True),
        sa.Column("error_code", sa.String(), nullable=True),
        sa.Column("error_message", sa.String(), nullable=True),
        _ts("started_at"),
        _ts("finished_at"),
        sa.CheckConstraint(_RESULT_STATUS, name=op.f("ck_evaluation_results_status")),
        _fk("evaluation_results", "evaluation_run_id", "evaluation_runs"),
        _fk("evaluation_results", "experiment_id", "experiments"),
        _fk("evaluation_results", "experiment_variant_id", "experiment_variants"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_results")),
        sa.UniqueConstraint(
            "experiment_variant_id",
            "repetition",
            "case_id",
            name=op.f("uq_evaluation_results_variant_rep_case"),
        ),
    )
    op.create_index(
        op.f("ix_evaluation_results_evaluation_run_id"),
        "evaluation_results",
        ["evaluation_run_id"],
    )
    op.create_index(
        "ix_evaluation_results_experiment_id_status",
        "evaluation_results",
        ["experiment_id", "status"],
    )
    op.create_table(
        "experiment_events",
        sa.Column("experiment_id", sa.String(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        _ts("created_at", nullable=False),
        _fk("experiment_events", "experiment_id", "experiments"),
        sa.PrimaryKeyConstraint(
            "experiment_id", "sequence", name=op.f("pk_experiment_events")
        ),
    )
    # Last, and no batch mode in this revision: a table rebuild drops triggers.
    # INSERT OR REPLACE deletes the clashing row without firing DELETE triggers, so an
    # insert that collides on a key must abort up front.
    frozen = " OR ".join(f"OLD.{c} IS NOT NEW.{c}" for c in _FROZEN)
    for table, clash in (
        (
            "experiment_variants",
            (
                "id = NEW.id OR (experiment_id = NEW.experiment_id "
                "AND (label = NEW.label "
                "OR (index_variant_id = NEW.index_variant_id "
                "AND retrieval_snapshot_id = NEW.retrieval_snapshot_id "
                "AND generation_snapshot_id = NEW.generation_snapshot_id)))"
            ),
        ),
        (
            "experiment_events",
            "experiment_id = NEW.experiment_id AND sequence = NEW.sequence",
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
            f"WHEN EXISTS (SELECT 1 FROM {table} WHERE {clash}) BEGIN "
            f"SELECT RAISE(ABORT, '{table} are immutable'); END"
        )
    op.execute(
        "CREATE TRIGGER experiments_frozen_columns BEFORE UPDATE ON experiments "
        f"WHEN {frozen} BEGIN "
        "SELECT RAISE(ABORT, 'experiment manifest and limits are immutable'); END"
    )
    op.execute(
        "CREATE TRIGGER experiments_no_delete BEFORE DELETE ON experiments BEGIN "
        "SELECT RAISE(ABORT, 'experiments are immutable history'); END"
    )
    op.execute(
        "CREATE TRIGGER experiments_no_replace BEFORE INSERT ON experiments "
        # id only: an idempotency_key clash must stay a UNIQUE IntegrityError for the create route
        "WHEN EXISTS (SELECT 1 FROM experiments WHERE id = NEW.id) BEGIN "
        "SELECT RAISE(ABORT, 'experiments are immutable history'); END"
    )


def downgrade() -> None:
    for name in _TRIGGER_NAMES:
        op.execute(f"DROP TRIGGER {name}")
    op.drop_table("experiment_events")
    op.drop_index("ix_evaluation_results_experiment_id_status", "evaluation_results")
    op.drop_index(op.f("ix_evaluation_results_evaluation_run_id"), "evaluation_results")
    op.drop_table("evaluation_results")
    op.drop_index(op.f("ix_evaluation_runs_experiment_id"), "evaluation_runs")
    op.drop_table("evaluation_runs")
    op.drop_index(op.f("ix_experiment_variants_experiment_id"), "experiment_variants")
    op.drop_table("experiment_variants")
    op.drop_index("ix_experiments_status_created_at", "experiments")
    op.drop_index(op.f("ix_experiments_dataset_version_id"), "experiments")
    op.drop_table("experiments")
