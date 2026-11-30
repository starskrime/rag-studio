"""SSE replay and concurrent API use against a real uvicorn process and a real Celery worker."""

import json
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from sqlalchemy import select

from app.db import session_scope
from app.models import PipelineEvent, PipelineRun, RunSnapshot

SLOW = {"items": 12, "sleep_s": 0.15}


@pytest.fixture
def live(pipeline_env, start_api, start_worker, storage_root, make_pdf):
    """A running API and worker; returns (base, set_stage, upload) helpers."""
    base = start_api()
    start_worker()
    httpx.post(f"{base}/knowledge-bases", json={"name": "kb"}).raise_for_status()
    kb = httpx.get(f"{base}/knowledge-bases").json()["items"][0]["id"]

    def set_stage(control: dict) -> None:
        path = storage_root / "test-stages" / "partition.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(control))

    def upload(pages: int) -> str:
        files = {"file": (f"{pages}.pdf", make_pdf(pages), "application/pdf")}
        r = httpx.post(f"{base}/knowledge-bases/{kb}/documents", files=files)
        assert r.status_code == 202, r.text
        return r.json()["run_id"]

    return base, set_stage, upload


def _read(
    base: str, run_id: str, last: int | None = None, stop_after: int | None = None
):
    """Collect (id, event) pairs from the stream; stop early to simulate a disconnect."""
    headers = {"Last-Event-ID": str(last)} if last else {}
    got: list[tuple[int, str]] = []
    url = f"{base}/pipeline-runs/{run_id}/events"
    with httpx.stream("GET", url, headers=headers, timeout=60) as r:
        assert r.status_code == 200
        current = {}
        for line in r.iter_lines():
            if line.startswith(("id: ", "event: ")):
                key, value = line.split(": ", 1)
                current[key] = value
            elif line == "" and current:
                got.append((int(current["id"]), current["event"]))
                current = {}
                if stop_after and len(got) >= stop_after:
                    break
    return got


def _wait_status(base: str, run_id: str, wanted: str) -> None:
    for _ in range(300):
        if httpx.get(f"{base}/pipeline-runs/{run_id}").json()["status"] == wanted:
            return
        time.sleep(0.1)
    raise AssertionError(f"run never reached {wanted}")


def test_reconnect_with_last_event_id_has_no_gap_or_duplicate(live):
    """AC10: events 1-5, a dropped client and a Last-Event-ID resume yield one gap-free sequence."""
    base, set_stage, upload = live
    set_stage(SLOW)
    run_id = upload(1)
    first = _read(base, run_id, stop_after=5)
    rest = _read(base, run_id, last=5)
    fresh = _read(base, run_id)
    assert [i for i, _ in first] == [1, 2, 3, 4, 5]
    assert [i for i, _ in first + rest] == list(range(1, len(first + rest) + 1))
    assert first + rest == fresh
    assert fresh[-1][1] == "run.completed"


def test_client_stays_attached_after_user_retry(live):
    """Review focus 7: after Retry a client resuming from the terminal id receives the new events."""
    base, set_stage, upload = live
    set_stage({"fail": True})
    run_id = upload(1)
    failed = _read(base, run_id)
    assert failed[-1][1] == "run.failed"
    set_stage(SLOW)
    assert httpx.post(f"{base}/pipeline-runs/{run_id}/retry").status_code == 202
    resumed = _read(base, run_id, last=failed[-1][0])
    assert resumed[0][0] == failed[-1][0] + 1
    assert resumed[-1][1] == "run.completed"


def test_concurrent_reads_and_uploads_while_the_worker_writes(live, tmp_path):
    """AC14: ten parallel requests against the real API during a run: no 5xx, no lock error, gap-free events."""
    base, set_stage, upload = live
    set_stage(SLOW)
    run_id = upload(1)
    doc_id = httpx.get(f"{base}/pipeline-runs/{run_id}").json()["document_id"]
    with session_scope() as s:
        run = s.get(PipelineRun, run_id)
        config_id = s.get(RunSnapshot, run.snapshot_id).canonical["config"][
            "version_id"
        ]

    def call(n: int) -> int:
        if n % 2:
            return httpx.get(
                f"{base}/pipeline-runs/{run_id}/stages", timeout=60
            ).status_code
        return httpx.post(
            f"{base}/documents/{doc_id}/ingest",
            headers={"Idempotency-Key": f"c{n}"},
            json={"config_version_id": config_id},
            timeout=60,
        ).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(call, range(10)))
    assert all(s < 500 for s in statuses), statuses
    _wait_status(base, run_id, "completed")
    with session_scope() as s:
        by_run: dict[str, list[int]] = {}
        for rid, seq in s.execute(
            select(PipelineEvent.run_id, PipelineEvent.sequence).order_by(
                PipelineEvent.run_id, PipelineEvent.sequence
            )
        ):
            by_run.setdefault(rid, []).append(seq)
    assert all(seqs == list(range(1, len(seqs) + 1)) for seqs in by_run.values())
    assert "database is locked" not in (tmp_path / "api.log").read_text()
