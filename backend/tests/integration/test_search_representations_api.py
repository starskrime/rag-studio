"""GET /pipeline-runs/{id}/search-representations over rows a real summarize stage wrote (fake model)."""

import pytest
from fastapi.testclient import TestClient

from app.ingestion import summarize
from app.main import app
from tests.integration.test_summarize_stage import llm, seed_run  # noqa: F401 (fixtures)

URL = "/api/v1/pipeline-runs/{}/search-representations"
SPECS = [("text",), ("text", "image"), ("image",), ("text", "table")]


@pytest.fixture
def run(env, llm):  # noqa: F811
    """A client and a run with one skipped, two completed and one failed chunk."""
    return TestClient(app), seed_run(env, SPECS, bad={3})


def test_list_returns_items_counts_and_excerpts(run):
    """Items follow design section 7, excerpts are capped at 300 chars and counts equal summary()."""
    client, run_id = run
    body = client.get(URL.format(run_id)).json()
    assert body["total"] == 4 and body["counts"] == summarize.summary(run_id)
    assert [i["status"] for i in body["items"]] == [
        "skipped",
        "completed",
        "completed",
        "failed",
    ]
    done = body["items"][1]
    assert done["ordinal"] == 1 and done["original_excerpt"] == "body 1"
    assert done["search_excerpt"] and len(done["search_excerpt"]) <= 300
    assert done["usage"]["input_tokens"] == 1000 and done["model"]


def test_status_filter(run):
    """`status=failed` returns only the failed row, with its error."""
    client, run_id = run
    body = client.get(URL.format(run_id), params={"status": "failed"}).json()
    assert body["total"] == 1 and body["items"][0]["error"]["code"] == "bad_request"


def test_pagination_orders_by_ordinal(run):
    """limit and offset slice the ordinal order; total stays the filtered count."""
    client, run_id = run
    body = client.get(URL.format(run_id), params={"limit": 2, "offset": 1}).json()
    assert [i["ordinal"] for i in body["items"]] == [1, 2] and body["total"] == 4


@pytest.mark.parametrize("params", [{"limit": 201}, {"limit": 0}, {"status": "nope"}])
def test_bad_query_is_422(run, params):
    """A limit outside 1..200 or an unknown status is rejected."""
    client, run_id = run
    assert client.get(URL.format(run_id), params=params).status_code == 422


def test_unknown_run_is_404(env):
    """A run id that does not exist is a 404."""
    assert TestClient(app).get(URL.format("nope")).status_code == 404


def test_response_has_no_ai_input_or_secrets(run):
    """The list never carries the model input or raw output."""
    client, run_id = run
    for item in client.get(URL.format(run_id)).json()["items"]:
        assert "ai_input" not in item and "ai_output" not in item
