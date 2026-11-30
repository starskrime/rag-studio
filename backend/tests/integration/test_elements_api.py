"""Run element list and detail, read from the enriched file a real stage run wrote."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.integration.test_partition_stage import (  # noqa: F401 (fixtures)
    child,
    pdf,
    run_stage,
)

API = "/api/v1/pipeline-runs"
pytestmark = pytest.mark.usefixtures("child")


@pytest.fixture
def run(env):
    """A client and the id of a run whose partition stage wrote seven elements."""
    return TestClient(app), run_stage(env)


def test_modality_filter_returns_only_matching_elements_and_the_filtered_total(run):
    """AC8: limit and offset page the filtered list; total is the full filtered count."""
    client, run_id = run
    res = client.get(
        f"{API}/{run_id}/elements?modality=formula&limit=1&offset=1"
    ).json()
    assert res["total"] == 2 and len(res["items"]) == 1
    assert res["items"][0]["modality"]["formula"]
    assert res["items"][0]["assets"][0]["url"].startswith("/api/v1/artifacts/")


def test_category_and_page_filters_and_order(run):
    """Items come sorted by order; category and page narrow the list."""
    client, run_id = run
    all_ = client.get(f"{API}/{run_id}/elements").json()
    assert [e["order"] for e in all_["items"]] == list(range(7)) and all_["total"] == 7
    assert (
        client.get(f"{API}/{run_id}/elements?category=Image&page=1").json()["total"]
        == 2
    )
    assert client.get(f"{API}/{run_id}/elements?page=2").json()["total"] == 0


@pytest.mark.parametrize("query", ["limit=500", "limit=0", "modality=audio"])
def test_bad_query_is_422_with_the_envelope(run, query):
    """AC8: limit above 200 and an unknown modality are validation errors."""
    client, run_id = run
    res = client.get(f"{API}/{run_id}/elements?{query}")
    assert res.status_code == 422 and "error" in res.json()


def test_unknown_run_and_run_without_partition_are_404(run, env):
    """run_not_found for an unknown run, partition_not_run when no artifact exists."""
    from app.ingestion import pipeline

    client, _ = run
    assert client.get(f"{API}/nope/elements").json()["error"]["code"] == "run_not_found"
    other = pipeline.launch_run(
        document_version_id="v1", config_version_id=env, idempotency_key="x"
    )[0].id
    res = client.get(f"{API}/{other}/elements")
    assert res.status_code == 404 and res.json()["error"]["code"] == "partition_not_run"


def test_detail_has_full_text_the_raw_element_and_404_for_unknown_id(run):
    """Detail returns the enriched element plus the raw dict at the same order."""
    client, run_id = run
    first = client.get(f"{API}/{run_id}/elements").json()["items"][0]
    res = client.get(f"{API}/{run_id}/elements/{first['element_id']}").json()
    assert res["raw"]["type"] == "Title" and res["text"] == first["text"]
    missing = client.get(f"{API}/{run_id}/elements/nope")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "element_not_found"
