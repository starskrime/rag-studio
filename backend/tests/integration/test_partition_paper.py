"""The real stage on the Transformer paper (worker image, `examples/` mounted): structure checks and a measurement file."""

import json
import shutil
from pathlib import Path

import pytest
from sqlalchemy import select
from test_partition_stage import DOC, artifacts, final_dir, run_stage, status

from app.config import get_settings
from app.db import session_scope
from app.models import StageExecution

PAPER = (
    Path(__file__).resolve().parents[3] / "examples/data/attention-is-all-you-need.pdf"
)
RESULTS = PAPER.parent / "spike-results/t08-stage-paper.json"

pytestmark = pytest.mark.slow


@pytest.mark.skipif(
    not PAPER.exists(), reason="run examples/download_transformer_paper.py"
)
def test_paper_run_stores_every_artifact_kind_and_writes_measured_counts(env, sent):
    """AC1-AC6: the real stage on the paper completes with images, tables and formulas; counts and time go to a file."""
    target = Path(get_settings().storage_root) / f"documents/{DOC}/original.pdf"
    target.parent.mkdir(parents=True)
    shutil.copy(PAPER, target)
    run_id = run_stage(env)
    assert status(run_id) == "completed"
    with session_scope() as s:
        row = s.scalars(
            select(StageExecution).where(
                StageExecution.run_id == run_id, StageExecution.stage == "partition"
            )
        ).one()
    rows = artifacts(run_id)
    elements = json.loads((final_dir(run_id) / "elements.json").read_text())["elements"]
    assert (
        row.counts["images"]
        and row.counts["tables"]
        and row.counts["formula_candidates"]
    )
    assert row.counts["elements"] == len(elements)
    assert all(
        (final_dir(run_id) / r.relative_path.rsplit("/", 1)[1]).is_file() for r in rows
    )
    RESULTS.write_text(
        json.dumps(
            {
                "counts": row.counts,
                "duration_ms": row.duration_ms,
                "artifacts_by_kind": {
                    k: sum(r.kind == k for r in rows)
                    for k in sorted({r.kind for r in rows})
                },
                "formula_pages": sorted(
                    {e["page_number"] for e in elements if e["modality"]["formula"]}
                ),
                "uncertain_reasons": sorted(
                    {x for e in elements for x in e["uncertain_reasons"]}
                ),
            },
            indent=2,
        )
    )
