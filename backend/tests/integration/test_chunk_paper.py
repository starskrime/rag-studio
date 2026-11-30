"""The real chain (partition, chunk, classify) on the Transformer paper for all five strategies, measured into a results file."""

import json
import shutil
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.ingestion import chunk, pipeline
from app.models import ConfigVersion, StageExecution
from app.pipeline_config import (
    ChunkBasic,
    ChunkCount,
    ChunkRecursive,
    ChunkTitle,
)
from tests.integration.test_chunk_stage import rows, with_chunking
from tests.integration.test_partition_stage import (
    DOC,
    artifacts,
    final_dir,
    run_stage,
    status,
)

PAPER = (
    Path(__file__).resolve().parents[3] / "examples/data/attention-is-all-you-need.pdf"
)
RESULTS = PAPER.parent / "spike-results/t09-paper.json"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/transformer_expectations.json"
STRATEGIES = {
    "title": ChunkTitle(),
    "basic": ChunkBasic(),
    "count_element": ChunkCount(),
    "count_token": ChunkCount(count_unit="token", target_count=500, overlap=50),
    "recursive": ChunkRecursive(),
}

pytestmark = pytest.mark.slow


def get_dpi(version_id: str) -> int:
    with session_scope() as s:
        return s.get(ConfigVersion, version_id).effective["partition"]["render_dpi"]


def stage_row(run_id: str, stage: str) -> StageExecution:
    with session_scope() as s:
        return s.scalars(
            select(StageExecution).where(
                StageExecution.run_id == run_id, StageExecution.stage == stage
            )
        ).one()


@pytest.mark.skipif(
    not PAPER.exists(), reason="run examples/download_transformer_paper.py"
)
def test_all_strategies_keep_every_element_and_visual_on_the_paper(env, sent):
    """AC2/AC4/AC5/AC6: no drops, figures with their own captions, standalone tables, formula flags, AC1 title defaults; numbers go to a file."""
    expected = json.loads(FIXTURE.read_text())
    target = Path(get_settings().storage_root) / f"documents/{DOC}/original.pdf"
    target.parent.mkdir(parents=True)
    shutil.copy(PAPER, target)
    pipeline.STAGES["chunk"] = chunk.chunk_stage
    pipeline.STAGES["classify"] = chunk.classify_stage
    measured = {}
    for name, group in STRATEGIES.items():
        env = with_chunking(env, group)  # each save builds on the previous revision
        run_id = run_stage(env, name)
        assert status(run_id) == "completed", name
        elements = json.loads((final_dir(run_id) / "elements.json").read_text())[
            "elements"
        ]
        by_id = {e["element_id"]: e for e in elements}
        chunks = rows(run_id)
        counts = stage_row(run_id, "chunk").counts
        assert counts["visual_elements"]["dropped"] == 0, name
        in_chunks = {r["element_id"] for c in chunks for r in c.source_elements}
        assert {e["element_id"] for e in elements if e["text"].strip()} <= in_chunks
        live = [c for c in chunks if c.status != "skipped"]
        assert all(c.status == "classified" for c in live), name

        image_chunks = {}
        for c in live:
            for a in c.asset_refs:
                if a["kind"] == "image":
                    image_chunks.setdefault(a["artifact_id"], []).append(c)
        images = [e for e in elements if e["modality"]["image"] and e["asset_ids"]]
        assert len(images) == 7
        assert all(len(image_chunks[a]) == 1 for e in images for a in e["asset_ids"])
        assert all(len({c.id for c in image_chunks[a]}) == 1 for a in image_chunks)
        assert not any(
            {a for e in images for a in e["asset_ids"]}
            <= {a["artifact_id"] for a in c.asset_refs}
            for c in live
        )
        for fig in expected["figures"]:
            caption = next(
                e
                for e in elements
                if e["page_number"] == fig["page"]
                and e["text"].startswith(fig["caption_starts"])
            )
            for e in (i for i in images if i["page_number"] == fig["page"]):
                (c,) = image_chunks[e["asset_ids"][0]]
                note = next(
                    n for n in c.association if n["element_id"] == e["element_id"]
                )
                assert note["method"] == "caption", (name, fig["id"])
                assert note["anchor_element_ids"] == [caption["element_id"]]
                assert caption["element_id"] in {
                    r["element_id"] for r in c.source_elements
                }
                assert fig["id"] + ":" in c.original_text

        tables = [c for c in live if c.table_html]
        assert len(tables) == counts["table_chunks"] == 4
        for c in tables:
            (ref,) = c.source_elements
            assert c.table_html == by_id[ref["element_id"]]["text_as_html"]
            assert [a["kind"] for a in c.asset_refs] == ["table_image"]
            assert c.association[0]["method"] == "table_standalone"

        formula_ids = {e["element_id"] for e in elements if e["modality"]["formula"]}
        formula_chunks = [
            c
            for c in live
            if formula_ids & {r["element_id"] for r in c.source_elements}
        ]
        assert formula_ids <= {
            r["element_id"] for c in formula_chunks for r in c.source_elements
        }
        for c in formula_chunks:
            assert "formula" in c.modalities and c.summarization_required
            assert {
                t.get("element_id") for t in c.classification["triggers"]
            } & formula_ids
        plain = [c for c in live if not c.summarization_required]
        assert plain and all(c.modalities == ["text"] for c in plain)

        if name == "title":
            assert (
                counts["effective_params"].items()
                >= {
                    "max_characters": 4000,
                    "new_after_n_chars": 3000,
                    "combine_text_under_n_chars": 0,
                    "multipage_sections": True,
                    "include_orig_elements": True,
                }.items()
            )
        measured[name] = {
            "run_id": run_id,
            "chunks": len(chunks),
            "skipped": counts["skipped"],
            "dropped_ids": 0,
            "visual_elements": counts["visual_elements"],
            "association_methods": counts["association_methods"],
            "classify": stage_row(run_id, "classify").counts,
            "formula_chunks": len(formula_chunks),
            "chunk_ms": stage_row(run_id, "chunk").duration_ms,
            "classify_ms": stage_row(run_id, "classify").duration_ms,
        }
        if name == "title":
            raw = json.loads((final_dir(run_id) / "elements_raw.json").read_text())
            measured["partition"] = {
                "render_dpi": get_dpi(env),
                "raw_elements": len(raw["elements"]),
                "enriched_elements": len(elements),
                "pages": raw["pages"].__len__(),
                "artifacts_by_kind": dict(Counter(r.kind for r in artifacts(run_id))),
                "partition_ms": stage_row(run_id, "partition").duration_ms,
            }
    RESULTS.write_text(json.dumps(measured, indent=2))
