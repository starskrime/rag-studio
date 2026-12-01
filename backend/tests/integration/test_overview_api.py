"""GET /overview/ingestion over real SQLite rows."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.db import session_scope
from app.ingestion.pipeline import PIPELINE_ORDER
from app.main import app
from app.models import KnowledgeBase, StageExecution
from tests.integration.test_summarize_stage import llm, seed_run  # noqa: F401 (fixtures)

URL = "/api/v1/overview/ingestion"


def test_overview_empty_returns_zero_counts_and_null_metrics(env):
    """With no runs, counts are 0 and every stage is listed with 0 runs and null percentiles."""
    body = TestClient(app).get(URL).json()
    assert body["counts"]["chunks"] == 0 and body["runs_by_status"] == {}
    assert body["recent_runs"] == [] and body["recent_failures"] == []
    assert [m["stage"] for m in body["stage_metrics"]] == list(PIPELINE_ORDER)
    assert all(
        m == {**m, "runs": 0, "p50_ms": None, "p95_ms": None}
        for m in body["stage_metrics"]
    )


def test_overview_counts_runs_by_status_failures_and_percentiles(env, llm):  # noqa: F811
    """Counts and percentiles come from the rows; failed stages list their error."""
    run_id = seed_run(env, [("text",), ("text", "image")])
    error = {"code": "boom", "message": "x", "correlation_id": "c"}
    now = datetime.now(UTC)
    with session_scope(write=True) as s:
        s.add_all(
            [
                StageExecution(run_id=run_id, stage="embed", attempt=i + 1, status="completed", duration_ms=d)
                for i, d in enumerate([10, 20, 30])
            ]
            + [StageExecution(run_id=run_id, stage="index", attempt=1, status="failed", error=error, finished_at=now)]
        )  # fmt: skip
    body = TestClient(app).get(URL).json()
    assert body["counts"]["chunks"] == 2 and body["runs_by_status"]["completed"] == 1
    embed = next(m for m in body["stage_metrics"] if m["stage"] == "embed")
    assert embed["runs"] == 3 and embed["p50_ms"] == 20 and embed["p95_ms"] == 30
    assert body["recent_failures"][0]["stage"] == "index"
    assert body["recent_failures"][0]["error"] == error


def test_overview_kb_filter_excludes_other_kb(env, llm):  # noqa: F811
    """A knowledge_base_id with no documents shows no runs; the owner's KB shows them."""
    seed_run(env, [("text",)])
    client = TestClient(app)
    with session_scope(write=True) as s:
        other = KnowledgeBase(
            name="o",
            name_key="o",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        s.add(other)
        s.flush()
        other_id = other.id
    assert (
        len(client.get(URL, params={"knowledge_base_id": "kb"}).json()["recent_runs"])
        == 1
    )
    assert (
        client.get(URL, params={"knowledge_base_id": other_id}).json()["recent_runs"]
        == []
    )
