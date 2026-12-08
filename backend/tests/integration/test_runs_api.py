"""Run routes over a file database with the broker mocked: ingest, read, retry, cancel, upload."""

import time
import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import session_scope, write_with_retry
from app.ingestion import pipeline
from app.main import app
from app.models import (
    Document,
    EmbeddingConnection,
    Outbox,
    PipelineRun,
    RunSnapshot,
    StageExecution,
)

API = "/api/v1"
D0 = str(uuid.UUID(int=0))  # the first seeded document (see the env fixture)


@pytest.fixture
def client(env, sent):
    """A TestClient over the seeded database with ten document versions."""
    return TestClient(app)


def _ingest(client, config, doc=D0, key="k", **body):
    return client.post(
        f"{API}/documents/{doc}/ingest",
        headers={"Idempotency-Key": key},
        json={"config_version_id": config, **body},
    )


def _count(model) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(model))


def _set_status(run_id: str, status: str) -> None:
    def go(s):
        s.get(PipelineRun, run_id).status = status

    write_with_retry(go)


def test_repeated_key_is_202_then_200_with_one_run(client, env, sent):
    """AC1: one key makes one run, snapshot and outbox row; the repeat answers 200 with the same id."""
    first = _ingest(client, env)
    again = _ingest(client, env)
    assert (first.status_code, again.status_code) == (202, 200)
    assert first.json() == again.json()
    assert first.json()["status"] == "pending"
    assert [_count(m) for m in (PipelineRun, RunSnapshot, Outbox)] == [1, 1, 1]
    assert len(sent) == 1


def test_idempotency_key_is_required_and_bounded(client, env):
    """The Idempotency-Key header is mandatory and capped at 128 characters (422 envelope)."""
    missing = client.post(
        f"{API}/documents/{D0}/ingest", json={"config_version_id": env}
    )
    long = _ingest(client, env, key="x" * 129)
    for r in (missing, long):
        assert (r.status_code, r.json()["error"]["code"]) == (422, "validation_error")


def test_unknown_inputs_are_404_and_bad_selectors_422(client, env):
    """Unknown document, foreign version and unknown config are 404; an unknown prompt purpose is 422."""
    assert _ingest(client, env, doc=str(uuid.uuid4())).status_code == 404
    assert _ingest(client, env, document_version_id="v1").status_code == 404
    assert _ingest(client, "nope", key="c").status_code == 404
    bad = _ingest(client, env, key="p", prompt_version_ids={"nope": "x"})
    assert (bad.status_code, bad.json()["error"]["code"]) == (422, "unknown_purpose")


def test_malformed_document_ids_are_422_on_ingest_and_list(client, env):
    """A document id that is not a UUID is refused with 422 before any lookup."""
    assert _ingest(client, env, doc="nope").status_code == 422
    assert client.get(f"{API}/documents/nope/runs").status_code == 422


def test_in_progress_conflict_and_other_config_allowed(client, env, other_config):
    """AC1b: a new key on the same inputs is 409 naming the run; another config runs alongside."""
    run_id = _ingest(client, env).json()["run_id"]
    dup = _ingest(client, env, key="k2")
    assert (dup.status_code, dup.json()["error"]["code"]) == (409, "run_in_progress")
    assert dup.json()["error"]["details"] == {"run_id": run_id}
    assert _ingest(client, other_config(env), key="k3").status_code == 202


def test_same_key_with_other_inputs_is_409(client, env, other_config):
    """A reused key with a different config is a 409 conflict, never a silent other run."""
    _ingest(client, env)
    r = _ingest(client, other_config(env))
    assert (r.status_code, r.json()["error"]["code"]) == (
        409,
        "idempotency_key_conflict",
    )


def test_run_stages_list_and_page(client, env):
    """GET run carries snapshot id and hash; stages follow the plan; the document page is newest first."""
    run_id = _ingest(client, env).json()["run_id"]
    run = client.get(f"{API}/pipeline-runs/{run_id}").json()
    with session_scope() as s:
        snapshot = s.get(RunSnapshot, run["snapshot_id"])
        stages = s.scalars(select(StageExecution.stage)).all()
    assert run["snapshot_hash"] == snapshot.hash
    assert (run["document_id"], run["filename"], run["version_number"]) == (
        D0,
        "0.pdf",
        1,
    )
    got = client.get(f"{API}/pipeline-runs/{run_id}/stages").json()
    assert [r["stage"] for r in got] == pipeline.plan() == stages
    assert got[0]["status"] == "completed"
    _ingest(client, env, doc=str(uuid.UUID(int=1)), key="other")
    page = client.get(f"{API}/documents/{D0}/runs?limit=1").json()
    assert (page["total"], page["limit"], page["offset"]) == (1, 1, 0)
    assert [r["id"] for r in page["items"]] == [run_id]
    for url in (
        "pipeline-runs/nope",
        "pipeline-runs/nope/stages",
        f"documents/{uuid.uuid4()}/runs",
    ):
        assert client.get(f"{API}/{url}").status_code == 404


def test_kb_runs_page_newest_first_across_documents(client, env):
    """The KB run list spans the KB's documents newest first, pages, and 404s an unknown KB."""
    first = _ingest(client, env).json()["run_id"]
    second = _ingest(client, env, doc=str(uuid.UUID(int=1)), key="other").json()[
        "run_id"
    ]
    page = client.get(f"{API}/knowledge-bases/kb/runs").json()
    assert page["total"] == 2
    assert [r["id"] for r in page["items"]] == [second, first]
    assert page["items"][0]["filename"] == "1.pdf"
    tail = client.get(f"{API}/knowledge-bases/kb/runs?limit=1&offset=1").json()
    assert [r["id"] for r in tail["items"]] == [first]
    assert client.get(f"{API}/knowledge-bases/nope/runs").status_code == 404


def test_cancel_and_retry_paths(client, env, sent):
    """Cancel is 202 then 409; retry is 409 until the run failed, then 202 with a new attempt."""
    run_id = _ingest(client, env).json()["run_id"]
    assert client.post(f"{API}/pipeline-runs/{run_id}/retry").status_code == 409
    cancelled = client.post(f"{API}/pipeline-runs/{run_id}/cancel")
    assert (cancelled.status_code, cancelled.json()["status"]) == (202, "cancelled")
    again = client.post(f"{API}/pipeline-runs/{run_id}/cancel")
    assert (again.status_code, again.json()["error"]["code"]) == (409, "run_terminal")
    retried = client.post(f"{API}/pipeline-runs/{run_id}/retry")
    assert (
        retried.status_code,
        retried.json()["status"],
        retried.json()["attempt"],
    ) == (
        202,
        "retrying",
        2,
    )
    assert len(sent) == 2
    for verb in ("retry", "cancel"):
        assert client.post(f"{API}/pipeline-runs/nope/{verb}").status_code == 404


def test_events_stream_headers_and_errors(client, env):
    """The SSE route replays after Last-Event-ID, sets proxy headers, 404s and 422s as documented."""
    run_id = _ingest(client, env).json()["run_id"]
    _set_status(run_id, "completed")
    url = f"{API}/pipeline-runs/{run_id}/events"
    r = client.get(url)
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["cache-control"] == "no-cache"
    assert r.headers["x-accel-buffering"] == "no"
    assert "id: 1\n" in r.text and "run.created" in r.text
    assert "id: 1\n" not in client.get(url, headers={"Last-Event-ID": "1"}).text
    assert client.get(url, headers={"Last-Event-ID": "abc"}).status_code == 422
    assert client.get(f"{API}/pipeline-runs/nope/events").status_code == 404


def test_openapi_lists_every_run_route(client):
    """The OpenAPI document contains each run route and the event-stream media type."""
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    expected = {
        "/api/v1/documents/{doc_id}/ingest": "post",
        "/api/v1/documents/{doc_id}/runs": "get",
        "/api/v1/knowledge-bases/{kb_id}/runs": "get",
        "/api/v1/pipeline-runs/{run_id}": "get",
        "/api/v1/pipeline-runs/{run_id}/stages": "get",
        "/api/v1/pipeline-runs/{run_id}/events": "get",
        "/api/v1/pipeline-runs/{run_id}/retry": "post",
        "/api/v1/pipeline-runs/{run_id}/cancel": "post",
    }
    for path, verb in expected.items():
        assert verb in paths[path]
    events = paths["/api/v1/pipeline-runs/{run_id}/events"]["get"]["responses"]["200"]
    assert "text/event-stream" in events["content"]


def test_upload_and_sample_start_a_run(kb_client, make_kb, make_pdf, sent):
    """AC11: an upload answers 202 with run_id; the run exists and latest_run shows on list and detail."""
    kb = make_kb()
    files = {"file": ("a.pdf", make_pdf(1), "application/pdf")}
    r = kb_client.post(f"{API}/knowledge-bases/{kb}/documents", files=files)
    body = r.json()
    assert r.status_code == 202
    doc_id, run_id = body["document"]["id"], body["run_id"]
    assert body["document"]["latest_run"] == {"id": run_id, "status": "pending"}
    assert len(sent) == 1 and sent[0][1]["args"] == [run_id]
    listed = kb_client.get(f"{API}/knowledge-bases/{kb}/documents").json()["items"]
    detail = kb_client.get(f"{API}/documents/{doc_id}").json()
    assert (
        listed[0]["latest_run"]
        == detail["latest_run"]
        == body["document"]["latest_run"]
    )
    run = kb_client.get(f"{API}/pipeline-runs/{run_id}").json()
    assert run["document_id"] == doc_id and run["status"] == "pending"
    again = kb_client.post(f"{API}/knowledge-bases/{kb}/documents", files=files)
    assert again.status_code == 409 and _count(PipelineRun) == 1


def test_failed_run_creation_rolls_back_the_upload(
    kb_client, make_kb, make_pdf, storage_root
):
    """Review focus 8: a failure while creating the run leaves no document row and no file."""
    kb = make_kb()
    client = TestClient(app, raise_server_exceptions=False)
    files = {"file": ("a.pdf", make_pdf(1), "application/pdf")}
    with patch("app.api.documents.create_run", side_effect=RuntimeError("boom")):
        r = client.post(f"{API}/knowledge-bases/{kb}/documents", files=files)
    assert r.status_code == 500
    assert _count(Document) == 0
    assert not list((storage_root / "documents").glob("*"))


def test_unreachable_broker_still_answers_202_with_pending_outbox(env, point_broker):
    """AC2 over HTTP: with Redis down the ingest is 202 and the outbox row stays pending."""
    point_broker("redis://127.0.0.1:1/0")
    started = time.monotonic()
    r = _ingest(TestClient(app), env)
    assert r.status_code == 202 and time.monotonic() - started < 8
    with session_scope() as s:
        outbox = s.scalar(select(Outbox))
    assert (outbox.status, outbox.attempts) == ("pending", 1)


def test_chunking_overrides_are_stored_resolved_and_change_the_hash(client, env):
    """A chunking override reaches the snapshot as a resolved value, matches the preview hash and splits the key."""
    ov = {"chunking": {"strategy": "recursive", "chunk_size": 400, "chunk_overlap": 40}}
    plain = _ingest(client, env, key="a")
    over = _ingest(client, env, key="b", overrides=ov)
    assert (
        over.status_code == 202
        and over.json()["snapshot_id"] != plain.json()["snapshot_id"]
    )
    with session_scope() as s:
        snap = s.get(RunSnapshot, over.json()["snapshot_id"])
        stored = snap.canonical["config"]["effective"]["chunking"]
        digest = snap.hash
    assert stored["strategy"] == "recursive" and stored["chunk_size"] == 400
    preview = client.post(
        f"{API}/snapshots/preview",
        json={
            "kind": "ingestion",
            "config_version_id": env,
            "document_version_id": "v0",
            "overrides": ov,
        },
    )
    assert preview.json()["hash"] == digest
    assert _ingest(client, env, key="b", overrides=ov).status_code == 200
    changed = {"chunking": {**ov["chunking"], "chunk_size": 500}}
    assert _ingest(client, env, key="b", overrides=changed).status_code == 409


def test_overrides_outside_chunking_groups_or_invalid_are_422(client, env):
    """Only the setup groups (partition, chunking, visual_association, embedding) may be overridden, and values are validated with field paths."""
    other = _ingest(client, env, overrides={"retrieval": {"top_k": 3}})
    bad = _ingest(
        client,
        env,
        overrides={
            "chunking": {
                "strategy": "recursive",
                "chunk_size": 100,
                "chunk_overlap": 500,
            }
        },
    )
    assert (other.status_code, bad.status_code) == (422, 422)
    assert bad.json()["error"]["code"] == "validation_error"


def test_embedding_override_is_checked_against_the_catalog_and_frozen(client, env):
    """A connected model chosen with dimensions null starts a run whose snapshot freezes it; unknown models and dimensions on it are 422."""
    write_with_retry(
        lambda s: s.add(
            EmbeddingConnection(
                name="lab",
                base_url="http://lab:8080/v1",
                model="bge",
                api_key="k",
                dimensions=768,
            )
        )
    )
    ov = {"embedding": {"model": "conn:lab", "dimensions": None}}
    r = _ingest(client, env, key="e", overrides=ov)
    assert r.status_code == 202
    with session_scope() as s:
        c = s.get(RunSnapshot, r.json()["snapshot_id"]).canonical
    assert c["overrides"] == ov
    assert c["config"]["effective"]["embedding"]["model"] == "conn:lab"
    assert c["models"]["embedding"]["id"] == "conn:lab"
    unknown = _ingest(client, env, key="u", overrides={"embedding": {"model": "nope"}})
    sized = _ingest(
        client,
        env,
        key="d",
        overrides={"embedding": {"model": "conn:lab", "dimensions": 256}},
    )
    codes = [
        {d["code"] for d in x.json()["error"]["details"]} for x in (unknown, sized)
    ]
    assert (unknown.status_code, sized.status_code) == (422, 422)
    assert "unknown_model" in codes[0] and "dimensions_unsupported" in codes[1]


def test_ingest_rejects_unknown_body_keys(client, env):
    """An ingest body with a key the schema does not declare is a 422 validation_error, not silently ignored."""
    r = _ingest(client, env, diagnostic="raw_text_only")
    assert (r.status_code, r.json()["error"]["code"]) == (422, "validation_error")
