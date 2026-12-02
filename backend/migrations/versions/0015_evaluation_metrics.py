"""evaluation_result_metrics, evaluation_judgments, evaluation_reviews

Revision ID: 0015_evaluation_metrics
Revises: 0014_experiments
Create Date: 2026-12-01 20:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0015_evaluation_metrics"
down_revision = "0014_experiments"
branch_labels = None
depends_on = None

_TRIGGER_NAMES = (
    "evaluation_judgments_succeeded_no_update",
    "evaluation_judgments_succeeded_no_delete",
    "evaluation_reviews_no_update",
    "evaluation_reviews_no_delete",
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
        "evaluation_result_metrics",
        sa.Column("result_id", sa.String(), nullable=False),
        sa.Column("metrics_version", sa.String(), nullable=False),
        sa.Column("anchors_total", sa.Integer(), nullable=False),
        sa.Column("covered_at", sa.JSON(), nullable=False),
        sa.Column("reciprocal_rank", sa.Float(), nullable=True),
        sa.Column("anchor_hits", sa.JSON(), nullable=False),
        sa.Column("candidate_hits", sa.JSON(), nullable=False),
        sa.Column("citations_total", sa.Integer(), nullable=False),
        sa.Column("citations_valid", sa.Integer(), nullable=False),
        sa.Column("citations_on_anchor", sa.Integer(), nullable=False),
        sa.Column("abstained", sa.Boolean(), nullable=False),
        sa.Column("unavailable_reason", sa.String(), nullable=True),
        _ts("computed_at", nullable=False),
        _fk("evaluation_result_metrics", "result_id", "evaluation_results"),
        sa.PrimaryKeyConstraint("result_id", name=op.f("pk_evaluation_result_metrics")),
    )
    op.create_table(
        "evaluation_judgments",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("result_id", sa.String(), nullable=False),
        sa.Column("judge_snapshot_id", sa.String(), nullable=False),
        sa.Column("prompt_version_id", sa.String(), nullable=False),
        sa.Column("requested_model", sa.String(), nullable=False),
        sa.Column("returned_model", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.JSON(), nullable=False),
        sa.Column("output", sa.JSON(), nullable=True),
        sa.Column("usage", sa.JSON(), nullable=True),
        sa.Column("cost_usd", sa.String(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(), nullable=True),
        sa.Column("error_message", sa.String(), nullable=True),
        _ts("created_at", nullable=False),
        _ts("finished_at"),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed')",
            name=op.f("ck_evaluation_judgments_status"),
        ),
        _fk("evaluation_judgments", "result_id", "evaluation_results"),
        _fk("evaluation_judgments", "judge_snapshot_id", "run_snapshots"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_judgments")),
        sa.UniqueConstraint(
            "result_id",
            "judge_snapshot_id",
            name=op.f("uq_evaluation_judgments_result_id_judge_snapshot_id"),
        ),
    )
    op.create_table(
        "evaluation_reviews",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("judgment_id", sa.String(), nullable=False),
        sa.Column("correctness", sa.Integer(), nullable=True),
        sa.Column("faithfulness", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(), nullable=False),
        _ts("created_at", nullable=False),
        sa.CheckConstraint(
            "correctness BETWEEN 0 AND 2",
            name=op.f("ck_evaluation_reviews_correctness"),
        ),
        sa.CheckConstraint(
            "faithfulness BETWEEN 0 AND 2",
            name=op.f("ck_evaluation_reviews_faithfulness"),
        ),
        _fk("evaluation_reviews", "judgment_id", "evaluation_judgments"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_reviews")),
    )
    op.create_index(
        "ix_evaluation_reviews_judgment_id", "evaluation_reviews", ["judgment_id"]
    )
    # Last, and no batch mode in this revision: a table rebuild drops triggers.
    for event in ("update", "delete"):
        op.execute(
            f"CREATE TRIGGER evaluation_judgments_succeeded_no_{event} "
            f"BEFORE {event.upper()} ON evaluation_judgments "
            "WHEN OLD.status = 'succeeded' BEGIN "
            "SELECT RAISE(ABORT, 'a succeeded judgment is immutable'); END"
        )
        op.execute(
            f"CREATE TRIGGER evaluation_reviews_no_{event} "
            f"BEFORE {event.upper()} ON evaluation_reviews BEGIN "
            "SELECT RAISE(ABORT, 'evaluation reviews are immutable'); END"
        )


def downgrade() -> None:
    for name in _TRIGGER_NAMES:
        op.execute(f"DROP TRIGGER {name}")
    op.drop_index("ix_evaluation_reviews_judgment_id", "evaluation_reviews")
    op.drop_table("evaluation_reviews")
    op.drop_table("evaluation_judgments")
    op.drop_table("evaluation_result_metrics")
