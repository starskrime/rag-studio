"""GET /pipeline-runs/{id}/chunks over chunks a real pipeline run wrote (fake model)."""

import pytest
from fastapi.testclient import TestClient

from app.ingestion import summarize
from app.ingestion.pipeline import StageResult
from app.main import app
from tests.integration.test_summarize_stage import llm, seed_run  # noqa: F401 (fixtures)

URL = "/api/v1/pipeline-runs/{}/chunks"
SPECS = [("text",), ("text", "image"), ("image",), ("text", "table")]
KEYS = {
    "chunk_id", "ordinal", "section", "pages", "modalities",
    "summarization_status", "skipped_reason", "preview",
}  # fmt: skip


@pytest.fixture
def run(env, llm):  # noqa: F811
    """A client and a summarized run: one skipped and three summarized chunks."""
    return TestClient(app), seed_run(env, SPECS)


def test_chunk_list_shape_order_and_total(run):
    """Items carry exactly the contract keys, ordered by ordinal."""
    client, run_id = run
    body = client.get(URL.format(run_id)).json()
    assert body["total"] == 4 and [i["ordinal"] for i in body["items"]] == [0, 1, 2, 3]
    assert all(set(i) == KEYS for i in body["items"])
    first = body["items"][0]
    assert first["section"] == "Doc" and first["preview"] == "body 0"
    assert first["summarization_status"] == "skipped"
    assert first["skipped_reason"] == "text_only"


def test_chunk_list_modality_filter_and_pagination_counts_match(run):
    """total equals the filtered rows; limit and offset page them; bad queries are 422."""
    client, run_id = run
    body = client.get(URL.format(run_id), params={"modality": "image"}).json()
    assert body["total"] == 2 and [i["ordinal"] for i in body["items"]] == [1, 2]
    page = client.get(
        URL.format(run_id), params={"modality": "image", "limit": 1, "offset": 1}
    ).json()
    assert page["total"] == 2 and [i["ordinal"] for i in page["items"]] == [2]
    for params in ({"limit": 201}, {"modality": "audio"}):
        assert client.get(URL.format(run_id), params=params).status_code == 422


def test_chunk_list_unknown_run_is_404(env):
    """A run id that does not exist is a 404."""
    assert TestClient(app).get(URL.format("nope")).status_code == 404


def test_chunk_list_status_null_before_summarize(env, monkeypatch):
    """Before summarize ran, status and reason are null."""
    monkeypatch.setattr(
        summarize,
        "summarize_stage",
        lambda ctx: StageResult(counts={}, artifact_refs=[]),
    )
    client = TestClient(app)
    run_id = seed_run(env, SPECS)
    items = client.get(URL.format(run_id)).json()["items"]
    assert {i["summarization_status"] for i in items} == {None}
