"""The PDF partition stage with the Unstructured child replaced by canned output: files, rows, counts, rerun, cancel."""

import json
import uuid
from collections import Counter
from pathlib import Path

import pymupdf
import pytest
from sqlalchemy import select, update

from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.ingestion import partition, pipeline
from app.ingestion.elements import counts
from app.models import Artifact, PipelineRun, StageExecution

DOC = str(uuid.UUID(int=0))
SCALE = 2  # layout pixels per point


def _coords(x0, y0, x1, y1) -> dict:
    pts = [[x0, y0], [x0, y1], [x1, y1], [x1, y0]]
    return {
        "points": [[x * SCALE, y * SCALE] for x, y in pts],
        "system": "PixelSpace",
        "layout_width": 612 * SCALE,
        "layout_height": 792 * SCALE,
    }


def _canned(crops: Path) -> list[dict]:
    def el(type_, text, box, **meta):
        return {
            "type": type_,
            "element_id": f"id{len(text)}{type_}{box[1]}",  # box top keeps the two images apart
            "text": text,
            "metadata": {
                "page_number": 1,
                "filetype": "application/pdf",
                "coordinates": _coords(*box),
                **meta,
            },
        }

    return [
        el("Title", "Layout fixture heading", (72, 56, 250, 78)),
        el("Image", "", (72, 240, 372, 420), image_path=str(crops / "figure-1-1.jpg")),
        el("FigureCaption", "Figure 1: A picture.", (72, 428, 250, 446), parent_id="x"),
        el(
            "Table",
            "r0c0",
            (72, 490, 372, 586),
            image_path=str(crops / "table-1-2.jpg"),
            text_as_html="<table><tr><td>r0c0</td></tr></table>",
        ),
        el("Formula", "x = y", (250, 600, 360, 640)),
        el("NarrativeText", "a = b + c (1)", (200, 660, 412, 690)),
        el("Image", "", (72, 700, 150, 760)),
    ]


@pytest.fixture
def pdf(env):
    """The generated one-page PDF stored where the seeded document row points."""
    path = Path(get_settings().storage_root) / f"documents/{DOC}/original.pdf"
    path.parent.mkdir(parents=True)
    with pymupdf.open() as doc:
        doc.new_page(width=612, height=792).insert_text((72, 72), "hello")
        doc.save(path)
    return path


@pytest.fixture
def child(monkeypatch, pdf, sent):
    """Replace the subprocess seam by a function writing the canned child output; returns its call list."""
    calls = []

    def fake(check_cancelled, spec):
        calls.append(spec)
        out, crops = (
            Path(spec["out_dir"]),
            Path(spec["params"]["extract_image_block_output_dir"]),
        )
        crops.mkdir(parents=True)
        for name in ("figure-1-1.jpg", "table-1-2.jpg"):
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 30, 20), False)
            pix.set_rect(pix.irect, (10, 120, 200))
            (crops / name).write_bytes(pix.tobytes("jpeg"))
        (out / "elements_raw_unstructured.json").write_text(json.dumps(_canned(crops)))
        (out / "child.json").write_text(
            json.dumps({"unstructured": "0.27.38", "unstructured_inference": None})
        )

    monkeypatch.setattr(partition, "run_child", fake)
    return calls


def run_stage(env, key="k") -> str:
    pipeline.STAGES["partition"] = partition.partition_stage
    run_id = pipeline.launch_run(
        document_version_id="v0", config_version_id=env, idempotency_key=key
    )[0].id
    pipeline.run_pipeline_task(run_id)
    return run_id


def artifacts(run_id) -> list[Artifact]:
    with session_scope() as s:
        return list(s.scalars(select(Artifact).where(Artifact.run_id == run_id)))


def final_dir(run_id) -> Path:
    return (
        Path(get_settings().storage_root) / f"artifacts/kb/{DOC}/v0/{run_id}/partition"
    )


def status(run_id) -> str:
    with session_scope() as s:
        return s.get(PipelineRun, run_id).status


def test_stage_writes_raw_and_enriched_json_crops_rows_and_counts(env, child):
    """AC1-AC6: raw JSON is the child's elements plus a wrapper; crops, rows and counts come from the same enriched file."""
    run_id = run_stage(env)
    final = final_dir(run_id)
    raw = json.loads((final / "elements_raw.json").read_text())
    enriched = json.loads((final / "elements.json").read_text())
    assert raw["elements"] == _canned(
        Path(raw["elements"][1]["metadata"]["image_path"]).parent
    )
    assert raw["partitioner"]["format"] == "pdf"
    assert raw["pages"] == [
        {"page_number": 1, "width_pts": 612, "height_pts": 792, "rotation": 0,
         "layout_width": 1224, "layout_height": 1584}
    ]  # fmt: skip
    rows = artifacts(run_id)
    assert Counter(r.kind for r in rows) == {
        "raw_partition_json": 1, "elements_enriched": 1, "image": 1,
        "table_image": 1, "formula_crop": 2,
    }  # fmt: skip
    by_path = {r.relative_path.rsplit("/", 1)[1]: r for r in rows}
    assert sorted(p.name for p in final.iterdir()) == sorted(by_path)
    formulas = [r for r in rows if r.kind == "formula_crop"]
    assert {r.page_number for r in formulas} == {1}
    assert all(r.provenance["source"] == "pymupdf_clip" for r in formulas)
    assert all(
        r.provenance["source"] == "unstructured_crop"
        for r in rows
        if r.kind in ("image", "table_image")
    )
    elements = enriched["elements"]
    assert [
        r.id for r in rows if r.element_id == elements[4]["element_id"]
    ] == elements[4]["asset_ids"]
    heuristic = elements[5]
    assert heuristic["uncertain"] and heuristic["asset_ids"]
    assert "image_crop_missing" in elements[6]["uncertain_reasons"]
    with session_scope() as s:
        stage = s.scalars(
            select(StageExecution).where(
                StageExecution.run_id == run_id, StageExecution.stage == "partition"
            )
        ).one()
    assert stage.counts == counts(elements)
    assert {ref["artifact_id"] for ref in stage.artifact_refs} == {r.id for r in rows}
    assert not list(final.glob("*.part"))
    assert not (Path(get_settings().storage_root) / f"runs/{run_id}/partition").exists()


def test_rerun_after_a_failure_after_the_swap_keeps_one_set_of_rows_and_ids(
    env, child, monkeypatch
):
    """AC9: a failed attempt leaves nothing mixed; the rerun has the same rows and ids."""
    real = partition.remove_tree
    monkeypatch.setattr(
        partition, "remove_tree", lambda p: (_ for _ in ()).throw(RuntimeError)
    )
    run_id = run_stage(env)
    assert status(run_id) == "failed"
    first = {r.id: r.sha256 for r in artifacts(run_id)}
    monkeypatch.setattr(partition, "remove_tree", real)
    pipeline.retry_run(run_id)
    pipeline.run_pipeline_task(run_id)
    assert status(run_id) == "completed"
    assert {r.id: r.sha256 for r in artifacts(run_id)} == first
    assert len(list(final_dir(run_id).iterdir())) == len(first)
    assert not list(final_dir(run_id).glob("*.part"))


def test_second_run_of_the_same_version_has_its_own_artifact_ids(env, child):
    """AC9: the run id is part of every artifact id, so two runs never share rows."""
    first, second = run_stage(env, "a"), run_stage(env, "b")
    assert {r.id for r in artifacts(first)}.isdisjoint(r.id for r in artifacts(second))
    assert status(second) == "completed"


def test_cancel_before_the_swap_leaves_no_final_directory_and_no_rows(
    env, child, monkeypatch
):
    """The swap and the rows come only after the last cancel check."""
    inner = partition.run_child

    def cancelling(check_cancelled, spec):
        inner(check_cancelled, spec)
        write_with_retry(
            lambda s: s.execute(update(PipelineRun).values(cancel_requested=True))
        )

    monkeypatch.setattr(partition, "run_child", cancelling)
    run_id = run_stage(env)
    assert status(run_id) == "cancelled"
    assert not final_dir(run_id).exists()
    assert artifacts(run_id) == []


def test_a_stale_attempt_writes_no_rows(env, child, monkeypatch):
    """A newer attempt owns the run: ctx.write is a no-op for this one."""
    inner = partition.run_child

    def superseded(check_cancelled, spec):
        inner(check_cancelled, spec)
        write_with_retry(
            lambda s: s.execute(
                update(PipelineRun).values(attempt=PipelineRun.attempt + 1)
            )
        )

    monkeypatch.setattr(partition, "run_child", superseded)
    run_id = run_stage(env)
    assert artifacts(run_id) == []


@pytest.mark.parametrize("seam", ["validate", "run_child"])
def test_a_stale_attempt_neither_deletes_the_work_dir_nor_swaps(
    env, child, monkeypatch, seam
):
    """After another attempt takes over, the old one leaves the shared work dir alone and never swaps."""
    inner = getattr(partition, seam)

    def superseded(*args, **kw):
        with session_scope() as s:
            work = (
                Path(get_settings().storage_root)
                / "runs"
                / s.scalar(select(PipelineRun.id))
            )
        work.joinpath("partition").mkdir(parents=True, exist_ok=True)
        (work / "partition" / "sentinel").write_text("x")
        write_with_retry(
            lambda s: s.execute(
                update(PipelineRun).values(attempt=PipelineRun.attempt + 1)
            )
        )
        return inner(*args, **kw)

    monkeypatch.setattr(partition, seam, superseded)
    run_id = run_stage(env)
    sentinel = (
        Path(get_settings().storage_root) / "runs" / run_id / "partition" / "sentinel"
    )
    assert sentinel.exists() and not final_dir(run_id).exists()
