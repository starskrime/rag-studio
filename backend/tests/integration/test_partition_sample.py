"""The setup sample partition: POST/GET, the worker task on a sliced PDF, failures, idempotent enqueue, cleanup."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from kombu.exceptions import OperationalError
from sqlalchemy import func, select

from app.config import get_settings
from app.db import session_scope
from app.ingestion import partition
from app.ingestion.partition import sample_partition
from app.ingestion.pipeline import StageError
from app.main import app
from app.models import PartitionSample
from app.worker import celery_app
from tests.integration.test_partition_stage import DOC

pytest_plugins = ["test_partition_stage"]  # its `pdf` and `child` fixtures

URL = "/api/v1/partition-samples"


def start(env, **body):
    return TestClient(app).post(
        URL, json={"document_version_id": "v0", "config_version_id": env, **body}
    )


def finished_sample(env, **body) -> dict:
    """POST a sample and run its worker task inline; returns the GET body."""
    sample_id = start(env, **body).json()["id"]
    sample_partition(sample_id)
    return TestClient(app).get(f"{URL}/{sample_id}").json()


def sample_rows() -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(PartitionSample))


def test_post_enqueues_once_and_a_repeat_returns_the_same_row(env, child, sent):
    """Two POSTs with equal partition inputs give one row and one queue message."""
    first, second = start(env), start(env)
    assert first.status_code == 202 and first.json()["status"] == "running"
    assert second.json()["id"] == first.json()["id"]
    assert [(n, kw["args"]) for n, kw in sent] == [
        ("app.sample_partition", [first.json()["id"]])
    ]


def test_a_changed_render_dpi_is_a_second_sample(env, child, sent):
    """Different partition inputs are a different sample and a second message."""
    first = start(env).json()["id"]
    second = start(env, partition={"render_dpi": 300}).json()["id"]
    assert first != second and len(sent) == 2 and sample_rows() == 2


def test_the_task_stores_counts_and_the_first_elements(env, child, sent):
    """The worker task writes the elements file, completes the row and the GET shows real counts."""
    body = finished_sample(env)
    assert body["status"] == "completed"
    assert body["counts"]["elements"] == 7 and body["counts"]["pages"] == 1
    assert (body["pages_sampled"], body["page_count"]) == (1, 1)
    assert body["elements"][0] == {
        "category": "Title",
        "page": 1,
        "text": "Layout fixture heading",
    }
    assert child[0]["params"]["extract_image_block_types"] == []


def test_a_five_page_pdf_is_cut_to_two_pages_for_the_child(
    env, child, sent, pdf, monkeypatch
):
    """The child receives a PDF of the first two pages only; the row keeps the original page count."""
    with pymupdf.open() as doc:
        for _ in range(5):
            doc.new_page()
        doc.save(pdf)
    seen = []
    inner = partition.run_child

    def spy(check_cancelled, spec):
        with pymupdf.open(spec["path"]) as sliced:
            seen.append(len(sliced))
        inner(check_cancelled, spec)

    monkeypatch.setattr(partition, "run_child", spy)
    body = finished_sample(env)
    assert seen == [2] and (body["pages_sampled"], body["page_count"]) == (2, 5)


def test_a_stage_error_is_stored_with_its_message_and_a_correlation_id(
    env, child, sent, monkeypatch
):
    """A failing child gives a failed row with the user-facing message, not an exception."""

    def fail(check_cancelled, spec):
        raise StageError("tesseract not found. Rebuild the worker image.")

    monkeypatch.setattr(partition, "run_child", fail)
    body = finished_sample(env)
    assert body["status"] == "failed"
    assert body["error"]["message"] == "tesseract not found. Rebuild the worker image."
    assert body["error"]["correlation_id"]


def test_an_unexpected_error_does_not_leak_its_text(env, child, sent, monkeypatch):
    """Only the fixed sentence is stored for an unplanned exception; the text stays in the log."""

    def fail(check_cancelled, spec):
        raise RuntimeError("/secret/path exploded")

    monkeypatch.setattr(partition, "run_child", fail)
    error = finished_sample(env)["error"]
    assert "secret" not in error["message"] and error["correlation_id"]


def test_a_failed_sample_is_enqueued_again_by_the_next_post(
    env, child, sent, monkeypatch
):
    """Retry is another POST: the failed row is reset to running and queued once more."""
    monkeypatch.setattr(
        partition,
        "run_child",
        lambda check_cancelled, spec: (_ for _ in ()).throw(StageError("no")),
    )
    sample_id = start(env).json()["id"]
    sample_partition(sample_id)
    again = start(env).json()
    assert again["id"] == sample_id and again["status"] == "running"
    assert again["error"] is None and len(sent) == 2


def test_broker_down_is_503_and_the_row_fails_so_a_retry_can_enqueue(
    env, child, monkeypatch
):
    """An unreachable queue gives 503 and a failed row, not a running row nobody will pick up."""

    def down(*args, **kw):
        raise OperationalError("down")

    monkeypatch.setattr(celery_app, "send_task", down)
    r = start(env)
    assert r.status_code == 503 and r.json()["error"]["code"] == "broker_unavailable"
    with session_scope() as s:
        assert s.scalar(select(PartitionSample.status)) == "failed"


def test_unknown_version_is_404_and_invalid_partition_is_422(env, child, sent):
    """The version must exist and the overridden partition group must validate."""
    assert start(env, document_version_id="nope").status_code == 404
    r = start(env, partition={"render_dpi": 0})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_deleting_the_document_removes_the_sample_row_and_file(env, child, sent):
    """Sample rows cascade with their version and the file lives in the document's artifact tree."""
    finished_sample(env)
    root = Path(get_settings().storage_root)
    assert list(root.glob(f"artifacts/kb/{DOC}/v0/samples/*/elements.json"))
    assert TestClient(app).delete(f"/api/v1/documents/{DOC}").status_code == 204
    assert sample_rows() == 0 and not (root / f"artifacts/kb/{DOC}").exists()


def test_a_running_row_past_the_partition_timeout_reads_as_failed(env, child, sent):
    """A sample whose worker died is reported failed, so the UI shows Retry; the next POST re-enqueues it."""
    sample_id = start(env).json()["id"]
    with session_scope() as s:
        old = datetime.now(UTC) - timedelta(
            seconds=get_settings().partition_timeout_s + 1
        )
        s.get(PartitionSample, sample_id).created_at = old
    got = TestClient(app).get(f"{URL}/{sample_id}").json()
    assert got["status"] == "failed" and got["error"]["code"] == "partition_timeout"
    assert start(env).json()["status"] == "running" and len(sent) == 2


def test_a_sample_of_a_deleted_document_leaves_no_file(env, child, sent, monkeypatch):
    """If the document is deleted while the sample runs, the worker writes no orphan elements.json."""
    sample_id = start(env).json()["id"]
    run_child = partition.run_child

    def delete_then_run(check_cancelled, spec):
        assert TestClient(app).delete(f"/api/v1/documents/{DOC}").status_code == 204
        return run_child(check_cancelled, spec)

    monkeypatch.setattr(partition, "run_child", delete_then_run)
    sample_partition(sample_id)
    assert not list(
        Path(get_settings().storage_root).glob("artifacts/kb/**/elements.json")
    )
