"""POST /chunk-preview on a canned T08 partition: parity with the stage, no writes, 404, 409, 422."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import session_scope
from app.main import app
from app.models import Chunk
from tests.integration.test_chunk_stage import (  # noqa: F401  (fixtures)
    VARIANTS,
    child,
    pdf,
    rows,
    run_chunk,
    stage_counts,
    with_chunking,
)
from tests.integration.test_classify_stage import classify_counts
from tests.integration.test_classify_stage import run_chunk as run_classify
from tests.integration.test_partition_sample import finished_sample

pytestmark = pytest.mark.usefixtures("child")

URL = "/api/v1/chunk-preview"


def preview(env, **body):
    return TestClient(app).post(
        URL, json={"document_version_id": "v0", "config_version_id": env, **body}
    )


def row_count() -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(Chunk))


def test_unknown_version_is_404(env):
    """AC9: a document version that does not exist is a 404 with the shared error shape."""
    r = preview(env, document_version_id="nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_without_a_matching_partition_is_409_with_the_hash(env):
    """AC9: no completed partition gives 409 partition_required with the version and the input hash."""
    r = preview(env)
    assert r.status_code == 409
    error = r.json()["error"]
    assert error["code"] == "partition_required"
    assert error["details"]["document_version_id"] == "v0"
    assert error["details"]["partition_config_hash"]


def test_a_finished_sample_serves_the_preview_and_says_so(env, sent):
    """A completed sample with equal partition inputs gives 200 with source.kind sample and its page counts."""
    finished_sample(env)
    r = preview(env)
    assert r.status_code == 200
    assert r.json()["source"] == {"kind": "sample", "pages_sampled": 1, "page_count": 1}
    assert r.json()["chunk_count"] > 0


def test_a_sample_for_other_partition_settings_does_not_serve_the_preview(env, sent):
    """The sample is matched on the partition inputs hash, so a changed render_dpi is 409 again."""
    finished_sample(env)
    assert preview(env, partition={"render_dpi": 300}).status_code == 409


def test_a_finished_run_beats_a_sample(env, sent):
    """The full run is the real partition: its source wins when both exist."""
    finished_sample(env)
    run_chunk(env)
    assert preview(env).json()["source"]["kind"] == "run"


def test_a_different_render_dpi_needs_its_own_partition(env):
    """AC9: a config whose partition inputs differ from the stored run is 409 even when another run exists."""
    run_chunk(env)
    r = preview(env, visual_association={"formula_crop_dpi": 200})
    assert r.status_code == 409


def test_overlap_above_size_is_422_with_field_paths(env):
    """AC10: invalid chunking parameters come back as validation_error with paths."""
    r = preview(
        env, chunking={"strategy": "recursive", "chunk_size": 100, "chunk_overlap": 500}
    )
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "validation_error"
    assert all(e["path"].startswith("chunking") for e in error["details"])


def test_limit_above_100_is_422(env):
    """AC9: limit is bounded to 1..100."""
    assert preview(env, limit=101).status_code == 422


@pytest.mark.parametrize("name", VARIANTS)
def test_preview_count_equals_the_stage_count_and_writes_nothing(env, name):
    """AC9/AC10: the preview calls the stage's build function, so counts agree; no row is added."""
    run_id = run_chunk(env, VARIANTS[name])
    before = row_count()
    body = preview(env, chunking=VARIANTS[name].model_dump()).json()
    assert body["chunk_count"] == len(rows(run_id)) == stage_counts(run_id)["chunks"]
    assert body["dropped"] == body["visual_elements"]["dropped"] == 0
    assert body["effective_params"] == stage_counts(run_id)["effective_params"]
    assert row_count() == before


def test_response_shape_histogram_paging_urls_and_modalities(env):
    """AC9: histogram bins sum to the live chunks, offset pages, assets carry artifact urls, modalities match classify."""
    run_id = run_classify(env)
    body = preview(env, limit=2).json()
    live = body["chunk_count"] - body["skipped"]
    assert sum(b["count"] for b in body["distribution"]["bins"]) == live
    assert body["distribution"]["unit"] == "characters"
    assert body["modality_counts"] == classify_counts(run_id)["by_modality"]
    assert len(body["chunks"]) == 2 and body["total"] == body["chunk_count"]
    paged = preview(env, limit=2, offset=1).json()["chunks"]
    assert paged[0]["ordinal"] == 1
    refs = [a for c in body["chunks"] for a in c["asset_refs"]]
    refs += [
        a for c in preview(env, limit=100).json()["chunks"] for a in c["asset_refs"]
    ]
    assert refs and all(a["url"].startswith("/api/v1/artifacts/") for a in refs)


def test_token_strategy_reports_tokens_and_the_tokenizer(env):
    """AC9: count/token chunks carry a token size and the response names the tokenizer."""
    run_chunk(env)
    body = preview(env, chunking=VARIANTS["count_token"].model_dump()).json()
    assert body["distribution"]["unit"] == "tokens"
    assert body["tokenizer"] == VARIANTS["count_token"].tokenizer
    assert all(c["tokens"] for c in body["chunks"] if c["status"] != "skipped")


def test_planned_counts_match_the_chunks_that_need_calls(env):
    """The plan counts one summarization call per live multimodal chunk and one embedding input per live chunk."""
    run_classify(env)
    body = preview(env, limit=100).json()
    live = [c for c in body["chunks"] if c["status"] != "skipped"]
    planned = body["planned"]
    assert planned["summarization_calls"] == sum(
        c["summarization_required"] for c in live
    )
    assert planned["embedding_inputs"] == body["chunk_count"] - body["skipped"]
    assert planned["text_tokens"] > 0
