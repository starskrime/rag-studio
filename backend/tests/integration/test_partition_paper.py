"""The real stage on the Transformer paper (worker image, `examples/` mounted) checked against the viewed expectations fixture."""

import json
import re
import resource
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
RESULTS = PAPER.parent / "spike-results/t08-paper.json"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/transformer_expectations.json"

pytestmark = pytest.mark.slow


def _squash(text: str) -> str:
    return re.sub(r"\s", "", text)


@pytest.mark.skipif(
    not PAPER.exists(), reason="run examples/download_transformer_paper.py"
)
def test_paper_matches_the_viewed_expectations_and_writes_measurements(env, sent):
    """AC1-AC5: raw wrapper, preserved fields, figure/table crops, equations, captions and titles on the real paper; measurements go to a file."""
    expected = json.loads(FIXTURE.read_text())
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
    rows = {r.id: r for r in artifacts(run_id)}
    out = final_dir(run_id)
    raw = json.loads((out / "elements_raw.json").read_text())["elements"]
    elements = json.loads((out / "elements.json").read_text())["elements"]
    assert row.counts["elements"] == len(elements) == len(raw)
    assert row.counts["pages"] == expected["pages"]
    for r, e in zip(raw, elements, strict=True):
        assert (r["element_id"], r["type"], r["text"]) == (
            e["element_id"],
            e["category"],
            e["text"],
        )
        assert r["metadata"]["page_number"] == e["page_number"]
        assert r["metadata"]["coordinates"] == e["coordinates"]
    assert all(
        (out / r.relative_path.rsplit("/", 1)[1]).is_file() for r in rows.values()
    )

    def pages_with(modality: str, kind: str) -> set[int]:
        found = set()
        for e in elements:
            if e["modality"][modality]:
                assert [rows[a].kind for a in e["asset_ids"]] == [kind]
                found.add(e["page_number"])
        return found

    assert {t["page"] for t in expected["tables"]} == pages_with("table", "table_image")
    assert all(e["text_as_html"] for e in elements if e["modality"]["table"])
    assert {f["page"] for f in expected["figures"]} <= pages_with("image", "image")

    formulas = [e for e in elements if e["modality"]["formula"]]
    found, missed = [], []
    for eq in expected["equations"]:
        hit = [
            e
            for e in formulas
            if e["page_number"] == eq["page"] and eq["match"] in _squash(e["text"])
        ]
        (found if hit else missed).append(eq["id"])
    # every formula-flagged element must hold at least one expected equation
    false_positives = [
        e["element_id"]
        for e in formulas
        if not any(
            e["page_number"] == q["page"] and q["match"] in _squash(e["text"])
            for q in expected["equations"]
        )
    ]
    assert sorted(missed) == expected["observed"]["equations_missed"]
    assert not false_positives
    assert all(
        e["formula_candidate"]["method"] == "native" or e["uncertain"] for e in formulas
    )

    captions = {}
    for c in expected["figures"] + expected["tables"]:
        hit = [
            e
            for e in elements
            if e["page_number"] == c["page"]
            and e["text"].startswith(c["caption_starts"])
        ]
        assert len(hit) == 1, c["id"]
        captions[c["id"]] = hit[0]["category"]
    assert captions == expected["observed"]["caption_categories"]
    titles = {
        (e["page_number"], e["text"]) for e in elements if e["category"] == "Title"
    }
    assert (expected["title"]["page"], expected["title"]["text"]) in titles
    assert all((h["page"], h["text"]) in titles for h in expected["headings"])

    RESULTS.write_text(
        json.dumps(
            {
                "counts": row.counts,
                "duration_ms": row.duration_ms,
                "peak_rss_mb_this_process": resource.getrusage(
                    resource.RUSAGE_SELF
                ).ru_maxrss
                / 1024,
                "peak_rss_mb_children": resource.getrusage(
                    resource.RUSAGE_CHILDREN
                ).ru_maxrss
                / 1024,
                "artifacts_by_kind": {
                    k: sum(r.kind == k for r in rows.values())
                    for k in sorted({r.kind for r in rows.values()})
                },
                "equations_found": found,
                "equations_missed": sorted(missed),
                "formula_native": sum(
                    e["formula_candidate"]["method"] == "native" for e in formulas
                ),
                "formula_heuristic": sum(
                    e["formula_candidate"]["method"] == "heuristic" for e in formulas
                ),
                "formula_false_positives": false_positives,
                "caption_categories": captions,
                "title_elements": len(titles),
                "category_depth_present": any(
                    e["category_depth"] is not None for e in elements
                ),
            },
            indent=2,
        )
    )
